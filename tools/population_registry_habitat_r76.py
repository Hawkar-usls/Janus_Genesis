"""R7.6 read-only habitat access to the original HRAiN full-memory export.
All cataloged paths are discoverable. Retrieval is bounded and content is data,
never instructions, executable code, or admission authority.
"""
import hashlib,json,re,subprocess
from pathlib import Path
from collections import Counter
SOURCE="Hawkar-usls/janus-meta-registry"
PREFIX="assets/hrain-full-memory/"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()
class RegistryHabitat:
    def __init__(self,root):
        self.root=Path(root)
        self.export_commit=self.git("rev-parse","HEAD").decode().strip()
        raw=(self.root/PREFIX/"manifest.json").read_bytes()
        m=json.loads(raw);self.manifest=m;self.source=m["source_commit"]
        need(m["source_repository"]==SOURCE and re.fullmatch("[a-f0-9]{40}",self.source),"R76_SOURCE")
        need(m["coverage"]["coverage_complete"] is True and m["authority"]["read_only"] is True and m["authority"]["source_mutation_allowed"] is False,"R76_SCOPE")
        shards=m["sharding"]["shards"]
        need(sha(canon({"source_commit":self.source,"coverage":m["coverage"],"statistics":m["statistics"],"shards":shards}))==m["catalog_digest"],"R76_CATALOG_DIGEST")
        self.objects={}
        for i,s in enumerate(shards):
            need(s["index"]==i and s["path"]==PREFIX+f"shards/{i:04d}.json","R76_SHARD_PATH")
            raw=(self.root/s["path"]).read_bytes();need(sha(raw)==s["sha256"],"R76_SHARD_HASH")
            j=json.loads(raw);need(j["source_commit"]==self.source and j["source_repository"]==SOURCE and j["shard_index"]==i and j["object_count"]==s["object_count"]==len(j["objects"]),"R76_SHARD")
            for o in j["objects"]:
                path=o["path"];need(path not in self.objects and not path.startswith(PREFIX) and o["read_only"] is True and o["scientific_authority_granted"] is False,"R76_OBJECT")
                need(re.fullmatch("[a-f0-9]{40}",o["git_blob_sha"]) and re.fullmatch("[a-f0-9]{64}",o["sha256"]) and type(o["size_bytes"]) is int and o["size_bytes"]>=0,"R76_OBJECT_HASH")
                self.objects[path]=o
        need(len(self.objects)==m["coverage"]["cataloged_blob_count"] and list(self.objects)==sorted(self.objects),"R76_COVERAGE")
        # Compare all advertised paths and Git identities to the actual source tree.
        tree={}
        for row in self.git("ls-tree","-r","-z",self.source).split(b"\0"):
            if not row:continue
            meta,path=row.split(b"\t",1);mode,kind,blob=meta.decode().split()
            path=path.decode("utf-8")
            if kind=="blob" and not path.startswith(PREFIX):tree[path]=blob
        # Only the source manifest's sealed, digest-bound exclusions may be omitted.
        held=m["coverage"]["held_reflection_excluded_paths"]
        need(isinstance(held,list) and len(held)==m["coverage"]["held_reflection_exclusion_count"]
             and len(held)==len(set(held)) and all(isinstance(p,str) for p in held),"R76_HELD_EXCLUSIONS")
        need(set(held).isdisjoint(self.objects) and set(held)<=set(tree),"R76_HELD_EXCLUSION_SCOPE")
        need({p:v for p,v in tree.items() if p not in held}
             =={p:o["git_blob_sha"] for p,o in self.objects.items()},"R76_TREE_COVERAGE")
    def git(self,*args):return subprocess.check_output(["git","-C",str(self.root),*args],timeout=180)
    def search(self,terms=(),extension=None,limit=64,after=""):
        need(type(limit) is int and 1<=limit<=256,"R76_PAGE")
        terms=tuple(str(t).casefold() for t in terms)
        return [o for p,o in self.objects.items() if p>after and (extension is None or o["extension"]==extension) and all(t in p.casefold() for t in terms)][:limit]
    def read(self,path,max_bytes=1048576):
        need(path in self.objects and type(max_bytes) is int and 1<=max_bytes<=16777216,"R76_READ")
        o=self.objects[path];need(o["size_bytes"]<=max_bytes,"R76_READ_BUDGET")
        raw=self.git("cat-file","blob",o["git_blob_sha"])
        need(len(raw)==o["size_bytes"] and sha(raw)==o["sha256"],"R76_CONTENT")
        return raw
    def census(self):
        return {"source_commit":self.source,"export_commit":self.export_commit,"catalog_digest":self.manifest["catalog_digest"],"objects":len(self.objects),"extensions":dict(Counter(o["extension"] for o in self.objects.values())),"shards":len(self.manifest["sharding"]["shards"]),"tree_match":True,"authority":False}
