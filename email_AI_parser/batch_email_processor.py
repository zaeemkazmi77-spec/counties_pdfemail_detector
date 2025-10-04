import os, re, json, time, argparse
from pathlib import Path
from typing import List, Dict, Any
from PIL import Image
from google import genai

SYSTEM_INSTRUCTIONS = """
You are an expert legal-document reader. You will be given a single page screenshot that
often contains a signature block at the end of a filing. Extract the 'email block' and return JSON.

Email block = the contact/signature section typically starting at or after a line like
'Respectfully submitted,' and including signature, attorney names, firm/company names,
address/phone/fax/email lines, and any 'Counsel for ...' line. If 'Respectfully submitted'
is missing, take the smallest contiguous block around the emails and contact info that
clearly represents the signature/contact section. Exclude footers, page numbers, and headings.

Rules:
- emails: match ANY TLD and list exactly as printed.
- phones: capture phone numbers anywhere in the block; keep formatting; include extensions (x, ext).
- fax_numbers: capture fax numbers anywhere in the block; keep formatting.
- people_lines: lines that look like individuals (e.g., contain 'Esq.' or personal names).
- organization_lines: law firms, agencies, companies, offices, or all-caps org names (exclude addresses).
- address: street addresses, cities, states, zip codes - combine into complete address strings.
- If there are multiple separate blocks, return each in 'blocks'; else one.

Return ONLY JSON using this schema (no commentary):
{
  "image_file": "<string>",
  "blocks": [
    {
      "emails": ["<string>", "..."],
      "phones": ["<string>", "..."],
      "fax_numbers": ["<string>", "..."],
      "people_lines": ["<string>", "..."],
      "organization_lines": ["<string>", "..."],
      "address": ["<string>", "..."]
    }
  ]
}
"""

PREFERRED_MODELS = [
    "models/gemini-2.5-flash",
    "models/gemini-2.5-pro",
    "models/gemini-flash-latest",
    "models/gemini-pro-latest",
]

def ensure_api_key(cli_key: str = "") -> str:
    key = cli_key or os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Set GOOGLE_API_KEY (or GEMINI_API_KEY) or pass --api-key.")
    return key

def make_client(api_key: str):
    return genai.Client(api_key=api_key)

def pick_model(client, requested: str):
    names = [m.name for m in client.models.list()]
    cands = [requested] + [m for m in PREFERRED_MODELS if m != requested]
    for name in cands:
        if name in names:
            return name
    for name in names:
        if "gemini" in name:
            return name
    raise RuntimeError("No suitable Gemini model found in your account.")

def load_image(path: Path) -> Image.Image:
    img = Image.open(path).convert("RGB")
    max_side = 2048
    if img.width > max_side or img.height > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return img

def normalize(parsed: Dict[str, Any], image_file: str) -> Dict[str, Any]:
    out = {"image_file": image_file, "blocks": []}
    blocks = parsed.get("blocks", [])
    if not isinstance(blocks, list) or not blocks:
        out["blocks"] = [{
            "emails": [], "phones": [], "fax_numbers": [],
            "people_lines": [], "organization_lines": [], "address": []
        }]
        return out
    cleaned = []
    for b in blocks:
        cleaned.append({
            "emails": b.get("emails",[]) or [],
            "phones": b.get("phones",[]) or [],
            "fax_numbers": b.get("fax_numbers",[]) or [],
            "people_lines": b.get("people_lines",[]) or [],
            "organization_lines": b.get("organization_lines",[]) or [],
            "address": b.get("address",[]) or [],
        })
    out["blocks"] = cleaned
    return out

def extract_block(client, model_name: str, img_path: Path) -> Dict[str, Any]:
    img = load_image(img_path)
    resp = client.models.generate_content(
        model=model_name,
        contents=[SYSTEM_INSTRUCTIONS, img],
        config={"response_mime_type": "application/json"},
    )
    text = (resp.text or "").strip()
    if not text:
        raise ValueError("Empty response from model.")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        t = text.strip().strip("`")
        t = re.sub(r"^json\s*", "", t, flags=re.I)
        return json.loads(t)

def process_batch(client, model_name: str, paths: List[Path], output_dir: Path, batch_num: int) -> List[Dict[str, Any]]:
    """Process a batch of files"""
    batch_records = []
    
    print(f"\n🔄 Processing Batch {batch_num} ({len(paths)} files)")
    print("=" * 50)
    
    for i, p in enumerate(paths, 1):
        tries = 0
        success = False
        
        # Check if file already processed
        out_path = output_dir / f"{p.stem}.json"
        if out_path.exists():
            print(f"[{i}/{len(paths)}] ⏭️  {p.name} (already processed)")
            # Load existing data
            try:
                with open(out_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    batch_records.append(data)
            except:
                pass
            continue
        
        while tries < 3 and not success:
            tries += 1
            try:
                print(f"[{i}/{len(paths)}] 🔍 Processing {p.name} (attempt {tries})...")
                
                data = extract_block(client, model_name, p)
                data["image_file"] = p.name
                data = normalize(data, p.name)
                
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                
                print(f"[{i}/{len(paths)}] ✅ Saved {out_path.name} ({len(data['blocks'])} block(s))")
                batch_records.append(data)
                success = True
                
                # Small delay between requests to be nice to the API
                if i < len(paths):  # Don't sleep after last file in batch
                    time.sleep(2)
                    
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    print(f"[{i}/{len(paths)}] ⚠️  Rate limit hit, waiting 30 seconds...")
                    time.sleep(30)
                else:
                    print(f"[{i}/{len(paths)}] ❌ Error (attempt {tries}): {e}")
                    if tries < 3:
                        time.sleep(3)
        
        if not success:
            print(f"[{i}/{len(paths)}] 💥 Failed after 3 attempts: {p.name}")
            # Create empty stub
            stub = normalize({"blocks": []}, p.name)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(stub, f, ensure_ascii=False, indent=2)
            batch_records.append(stub)
    
    return batch_records

def main():
    ap = argparse.ArgumentParser("Batch Gemini email-block parser with rate limit handling.")
    ap.add_argument("input", help="Folder with screenshots (e.g., test_screenshots)")
    ap.add_argument("--glob", default="*.png", help="Glob, e.g. *.png or *email_found.png")
    ap.add_argument("--model", default="models/gemini-2.5-flash", help="Model id")
    ap.add_argument("--api-key", default="", help="API key (or use env var)")
    ap.add_argument("--output-dir", default="json_outputs_batch", help="Output directory")
    ap.add_argument("--all-json", default="all_batch_results.json", help="Master JSON file")
    ap.add_argument("--batch-size", type=int, default=10, help="Files per batch (default: 10)")
    ap.add_argument("--batch-delay", type=int, default=60, help="Seconds between batches (default: 60)")
    args = ap.parse_args()

    api_key = ensure_api_key(args.api_key)
    client = make_client(api_key)
    model_name = pick_model(client, args.model)
    
    input_dir = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(exist_ok=True)
    
    print("🚀 Batch Email Block Processor")
    print("=" * 50)
    print(f"📁 Input: {input_dir}")
    print(f"📁 Output: {output_dir}")
    print(f"🤖 Model: {model_name}")
    print(f"📦 Batch size: {args.batch_size} files")
    print(f"⏱️  Batch delay: {args.batch_delay} seconds")
    
    paths = sorted(input_dir.glob(args.glob))
    if not paths:
        print(f"❌ No files found matching pattern: {args.glob}")
        return

    print(f"📊 Found {len(paths)} files to process")
    
    # Split into batches
    batches = [paths[i:i + args.batch_size] for i in range(0, len(paths), args.batch_size)]
    print(f"🔢 Split into {len(batches)} batches")
    
    all_records = []
    
    for batch_num, batch_paths in enumerate(batches, 1):
        print(f"\n⏰ Starting batch {batch_num}/{len(batches)} at {time.strftime('%H:%M:%S')}")
        
        batch_records = process_batch(client, model_name, batch_paths, output_dir, batch_num)
        all_records.extend(batch_records)
        
        print(f"✅ Batch {batch_num} complete: {len(batch_records)} files processed")
        
        # Wait between batches (except after the last batch)
        if batch_num < len(batches):
            print(f"⏳ Waiting {args.batch_delay} seconds before next batch...")
            print(f"   Next batch starts at: {time.strftime('%H:%M:%S', time.localtime(time.time() + args.batch_delay))}")
            
            # Countdown timer
            for remaining in range(args.batch_delay, 0, -10):
                if remaining <= 10:
                    for i in range(remaining, 0, -1):
                        print(f"   ⏰ {i}...", end=" ", flush=True)
                        time.sleep(1)
                    print()
                else:
                    print(f"   ⏰ {remaining} seconds remaining...")
                    time.sleep(10)
    
    # Save master JSON
    master_path = output_dir / args.all_json
    with open(master_path, "w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)
    
    print(f"\n🎉 ALL BATCHES COMPLETE!")
    print("=" * 50)
    print(f"📊 Total files processed: {len(all_records)}")
    print(f"📁 Individual JSONs: {output_dir}")
    print(f"📋 Master JSON: {master_path}")
    print(f"⏰ Finished at: {time.strftime('%H:%M:%S')}")
    
    # Summary stats
    successful = sum(1 for r in all_records if r.get("blocks") and any(b.get("emails") for b in r["blocks"]))
    print(f"✅ Files with emails found: {successful}/{len(all_records)}")

if __name__ == "__main__":
    main()