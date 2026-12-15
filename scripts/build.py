"""Render a standalone price comparison page from the last collected catalog."""
import argparse
import html
import json
import os
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT=Path(__file__).resolve().parents[1]

def display_day(value):
    parsed=date.fromisoformat(value)
    return f"{parsed.year}. {parsed.month:02d}. {parsed.day:02d}."

def render(source, output):
    catalog=json.loads(source.read_text(encoding="utf-8"))
    items=catalog["items"]
    if not items or len({item["id"] for item in items})!=len(items):
        raise ValueError("Missing products or duplicate IDs")
    embed=json.dumps(items, ensure_ascii=False, separators=(",",":"))
    for char,escape in [("<",r"\u003c"),(">",r"\u003e"),("&",r"\u0026"),("\u2028",r"\u2028"),("\u2029",r"\u2029")]:
        embed=embed.replace(char,escape)
    page=(ROOT/"web"/"template.html").read_text(encoding="utf-8")
    tokens={"__INVENTORY__":display_day(catalog["inventoryDate"]),
            "__COUNT__":str(len(items)), "__ONLINE__":str(sum(bool(item["online"]) for item in items)),
            "__CHECKED__":display_day(catalog["checkedDate"]), "__ITEMS__":embed}
    for token, value in tokens.items():
        if page.count(token)!=1:
            raise ValueError(f"Invalid template placeholder {token}")
        page=page.replace(token, value if token=="__ITEMS__" else html.escape(value))
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary=None
    try:
        with NamedTemporaryFile(mode="w",encoding="utf-8",dir=output.parent,delete=False) as f:
            temporary=Path(f.name)
            f.write(page)
        os.replace(temporary,output)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    print(f"{len(items)} items, comparison date {catalog['checkedDate']}, built {output.name}")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog",type=Path,default=ROOT/"data"/"catalog.json")
    p.add_argument("--out",type=Path,default=ROOT/"_site"/"index.html")
    args=p.parse_args()
    render(args.catalog,args.out)
