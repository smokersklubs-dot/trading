"""Read public academic deposit metadata only. No raw price data in logs."""
import json,urllib.request,urllib.parse,csv,io,hashlib
BASE="https://data.mendeley.com/public-api/datasets/5tv4bmrrf8/files?folder_id=root&version=2"
NAMES={"BITCOIN24.csv","ETHEREUM.csv","LITECOIN24.csv"}
def get(url,limit):
    p=urllib.parse.urlparse(url)
    if p.scheme!="https" or not p.hostname or not (p.hostname=="data.mendeley.com" or p.hostname.endswith(".mendeley.com") or p.hostname.endswith(".elsevier.com") or p.hostname.endswith(".amazonaws.com")):
        raise ValueError("Unexpected download host")
    req=urllib.request.Request(url,headers={"User-Agent":"SKLUBS research metadata inspection","Accept":"*/*"})
    with urllib.request.urlopen(req,timeout=30) as r:
        raw=r.read(limit+1)
    if len(raw)>limit:raise ValueError("Size limit")
    return raw
def metadata():
    obj=json.loads(get(BASE,2_000_000))
    if isinstance(obj,dict):
        print("F05_METADATA_KEYS",list(obj))
        obj=obj.get("files",obj.get("data",obj.get("items",obj.get("results",[]))))
    return obj
def main():
    files=metadata()
    found=set()
    print("F05_FILE_COUNT",len(files))
    for f in files:
        name=f.get("filename") or f.get("name")
        print("F05_FILE",name,list(f))
        if name not in NAMES:continue
        content=f.get("content_details",{})
        url=content.get("download_url") or f.get("download_url")
        if not url:raise ValueError("No download URL")
        found.add(name)
        raw=get(url,2_000_000)
        rows=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        print("F05_ACADEMIC "+json.dumps({"name":name,"id":f.get("id"),"sha256":hashlib.sha256(raw).hexdigest(),"rows":len(rows)-1,"header":rows[0],"first_date":rows[1][0],"last_date":rows[-1][0]}))
    if found!=NAMES:raise ValueError("Missing expected files: "+str(sorted(NAMES-found)))
if __name__=="__main__":main()
