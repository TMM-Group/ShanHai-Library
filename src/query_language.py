"""Small, non-executable query language. Boolean operations are over paper IDs."""
import re
import unicodedata
from functools import lru_cache

FIELDS = {
    "title": "title", "year": "year", "journal": "journal", "author": "author",
    "authors": "author", "tag": "tag", "tags": "tag", "software": "software",
    "doi": "doi", "arxiv": "arxiv", "arxiv_id": "arxiv", "category": "category",
    "abstract": "abstract", "file": "file", "filename": "file", "id": "id",
    "table": "table", "表格": "table", "formula": "formula", "公式": "formula",
    "si": "si", "body": "body", "main": "body", "fulltext": "fulltext",
    "has": "has", "标题": "title", "题名": "title", "作者": "author", "期刊": "journal",
    "年份": "year", "分类": "category", "软件": "software", "标签": "tag",
    "摘要": "abstract", "正文": "body", "附件": "si", "全文": "fulltext",
}
FIELD = re.compile(r'(' + '|'.join(FIELDS) + r'):', re.I)
SI_YES = {"1","yes","true","是","有","y"}
SI_NO = {"0","no","false","否","无","n"}
DASH = str.maketrans("−‐‑–—", "-----")


def normalize(s):
    s = unicodedata.normalize("NFKC", s).translate(DASH).strip()
    if "\\" in s:
        s = re.sub(r"(?<=[A-Za-z])\\\((\d+)\\\)",r"\1",s)
    if "_" in s:
        s = re.sub(r"(?<=[A-Za-z])_\{?(\d+)\}?",r"\1",s)
    if "\\" in s:
        s = re.sub(r"\\(?:mathrm|ce)\{([A-Za-z0-9.]+)\}",r"\1",s)
    return s


def tokens(s):
    """Outside quotes, only uppercase operators are reserved. Keep Ca(OH)2 intact."""
    pos = 0
    while pos < len(s):
        ch = s[pos]
        if ch.isspace():
            pos += 1
            continue
        field = FIELD.match(s,pos)
        if field:
            yield "field", FIELDS[field[1].casefold()]
            pos = field.end()
        elif ch in "()":
            yield ch,ch
            pos += 1
        elif ch == '"':
            end = s.find('"',pos+1)
            if end < 0 or not s[pos+1:end].strip():
                raise ValueError("请检查双引号及引号内的检索词。")
            yield "literal",s[pos+1:end].strip()
            pos = end+1
        else:
            start = pos
            while pos < len(s) and not s[pos].isspace() and s[pos] not in '()"':
                pos += 1
            # Preserve internal parentheses in chemical formulae and DOI suffixes.
            if s[start:pos] not in ("AND","NOT","OR"):
                while pos < len(s) and s[pos] == "(":
                    tail = re.match(r"\([^\s()]+\)[^\s()\"“”]*",s[pos:])
                    if not tail:
                        break
                    pos += tail.end()
            word = s[start:pos]
            yield (word if word in ("AND","NOT","OR") else "word"),word
    yield "end",""


def concepts(stream,aliases):
    """Recognize unquoted multiword glossary entries as one concept."""
    sequence=list(stream)
    position=0
    while position<len(sequence):
        kind,value=sequence[position]
        position+=1
        if kind=="word" and aliases:
            candidate=value
            for i in range(position,min(position+7,len(sequence))):
                if sequence[i][0]!="word":
                    break
                candidate+=" "+sequence[i][1]
                if candidate.casefold() in aliases:
                    value=candidate
                    position=i+1
        yield kind,value


def year_range(s):
    if re.fullmatch(r"\d{4}",s):
        return int(s),int(s)
    comparison = re.fullmatch(r"(>=|<=|>|<)(\d{4})",s)
    if comparison:
        val = int(comparison[2])
        if s.startswith(">"):
            return val+(comparison[1]==">"),9999
        return 0,val-(comparison[1]=="<")
    pair = re.fullmatch(r"(\d{4})?(?:-|\.\.)(\d{4})?",s)
    if pair and (pair[1] or pair[2]):
        low,high = int(pair[1] or 0),int(pair[2] or 9999)
        if low<=high:
            return low,high
    raise ValueError("年份示例：year:2024、year:2020-2025、year:>=2022。")


class Plan:
    """Indexes in the expression tree refer to (field, alternatives) pairs."""
    def __init__(self,query,expand,groups=None):
        self.leaves = []
        self.positive = set()
        self.expand = expand
        self.advanced = False
        if groups is not None:
            self.tree = self.join("AND",[self.add("",g,False) for g in groups])
            return
        raw=tokens(normalize(query).replace('“','"').replace('”','"'))
        self.stream = concepts(raw,getattr(expand,"aliases",{}))
        self.peek = next(self.stream)
        self.tree = self.expression("",False,0)
        if not self.check("end"):
            raise ValueError("请检查检索式括号。")

    @staticmethod
    def join(op,items):
        if not items:
            raise ValueError("检索式缺少关键词。")
        return items[0] if len(items)==1 else (op,items)

    def add(self,field,alternatives,negated):
        if len(self.leaves)>=12:
            raise ValueError("全文检索最多 12 组词，请缩短查询。")
        if not alternatives or not any(re.search(r"[^\W_]",s) for s in alternatives):
            raise ValueError("请输入有效的检索词。")
        if field=="year":
            year_range(alternatives[0])
        if field=="has":
            if alternatives[0].casefold()!="si":
                raise ValueError("附件筛选请用 has:si 或 si:false。")
            field,alternatives="has_si",["true"]
        if field=="si" and alternatives[0].casefold() in SI_YES|SI_NO:
            field="has_si"
        idx = len(self.leaves)
        self.leaves.append((field,alternatives))
        if not negated:
            self.positive.add(idx)
        return idx

    def check(self,token):
        return self.peek[0]==token

    def take(self):
        kind,value = self.peek
        if kind=="end":
            raise ValueError("检索式缺少关键词。")
        if kind not in ("word","literal"):
            self.advanced=True
        self.peek = next(self.stream)
        return kind,value

    def expression(self,field,negated,depth):
        # NOT binds more tightly than explicit or implicit AND; OR binds last.
        terms = []
        choices = []
        while True:
            terms.append(self.factor(field,negated,depth))
            if self.check("OR"):
                self.take()
                choices.append(self.join("AND",terms))
                terms=[]
            elif self.check("AND"):
                self.take()
            elif self.peek[0] in (")","end"):
                break
        choices.append(self.join("AND",terms))
        return self.join("OR",choices)

    def factor(self,field,negated,depth):
        if depth>16:
            raise ValueError("检索式嵌套过深。")
        kind,word = self.take()
        if kind=="NOT":
            return ("NOT",[self.factor(field,not negated,depth+1)])
        if kind=="field":
            return self.factor(word,negated,depth+1)
        if kind=="(":
            child = self.expression(field,negated,depth+1)
            if not self.check(")"):
                raise ValueError("检索式缺少右括号。")
            self.take()
            return child
        if kind not in ("word","literal"):
            raise ValueError("请检查 AND、OR、NOT 和括号的位置。")
        if kind=="literal" or field not in ("","title","abstract","body","si","fulltext","table","formula"):
            groups = [[word]]
        else:
            groups = self.expand(word)
        return self.join("AND",[self.add(field,g,negated) for g in groups])

    def accepts(self,mask):
        """Evaluate a single page with its enclosing paper predicates applied."""
        def visit(node):
            if isinstance(node,int):
                return bool(mask & (1 << node))
            op,children=node
            if op=="NOT":
                return not visit(children[0])
            return (all if op=="AND" else any)(visit(child) for child in children)
        return visit(self.tree)

    def evaluate(self,universe,sets):
        def visit(node):
            if isinstance(node,int):
                return sets[node]
            op,children=node
            values=[visit(c) for c in children]
            if op=="NOT":
                return universe-values[0]
            return set.intersection(*values) if op=="AND" else set.union(*values)
        return visit(self.tree)


def stamp(path):
    try:
        st=path.stat()
        return st.st_mtime_ns,st.st_size
    except FileNotFoundError:
        return (0,0)


def version(path):
    return tuple(stamp(p) for p in (path,path.with_name("citation_metadata.json"),
                                  path.with_name("software_evidence.json"),
                                  path.with_name("research.sqlite3"),path.with_name("research.sqlite3-wal"),
                                  path.with_name("dsh-preferences.json")))


def flatten(value):
    if isinstance(value,dict):
        return " ".join(flatten(x) for x in value.values())
    if isinstance(value,(tuple,list)):
        return "\n".join(flatten(x) for x in value)
    return str(value) if value is not None else ""


def fold(value):
    return normalize(flatten(value)).casefold()


def record(row):
    key=row["id"]
    files=row.get("docs",row.get("documents",[]))
    fields={
        "id":key, "year":row.get("year"), "title":(row.get("title_en"),row.get("title_zh")),
        "abstract":(row.get("abstract_en") or row.get("source_excerpt_en"),row.get("abstract_zh")),
        "author":row.get("authors"),
        "journal":(row.get("journal"),row.get("journal_abbr")),
        "doi":row.get("doi"), "arxiv":row.get("arxiv_id"), "category":row.get("category"),
        "tag":row.get("tags"), "software":row.get("software"),
        "file":(row.get("pdf_path"),row.get("original_names"),
                [d.get("path",d.get("pdf_path")) for d in files]),
    }
    out={k:fold(v) for k,v in fields.items()}
    out["_all"]="\n".join(out.values())
    out["has_si"]=any(d.get("role") in ("supplement","si") and not d.get("missing") for d in files)
    return out


@lru_cache(maxsize=1)
def _base(path,revision):
    if not revision[0][1]:
        return {}
    if __package__:
        from . import workspace
    else:
        import workspace
    return {pid:record(row) for pid,row in workspace.catalog(path.parent).items()}


@lru_cache(maxsize=1)
def records(path,revision):
    rows=_base(path,revision[:3])
    if not any(size for _,size in revision[3:]):
        return rows
    if __package__:
        from .research_store import ResearchStore
    else:
        from research_store import ResearchStore
    # Do not index notes, even if the user searches for an exact phrase they contain.
    overlay=ResearchStore(path.parent,readonly=True).handle("state",{})["records"]
    result=rows.copy()
    for pid,entry in overlay.items():
        if pid in rows and ("tags" in entry or "software" in entry):
            updated=result[pid]=rows[pid].copy()
            if "tags" in entry:
                updated["tag"]=fold(entry["tags"])
            if "software" in entry:
                updated["software"]=fold(entry["software"])
            updated["_all"]="\n".join(v for k,v in updated.items() if k not in ("_all","has_si"))
    return result


def metadata(rows,field,alternatives):
    if field=="year":
        low,high=year_range(alternatives[0])
        return {pid for pid,r in rows.items() if re.fullmatch(r"\d{4}",r[field]) and low<=int(r[field])<=high}
    if field=="has_si":
        yes=alternatives[0].casefold() in SI_YES
        return {pid for pid,r in rows.items() if r[field]==yes}
    words=list(dict.fromkeys(fold(s) for s in alternatives))
    if field in ("", "title", "abstract", "tag", "software"):
        # Short Latin acronyms need word boundaries: e.g. NEP is not "nephelauxetic".
        short = [w for w in words if re.fullmatch("[a-z]{1,4}",w)]
        if short:
            terms = [w for w in words if w not in short]
            # str.find skips long nonmatching abstracts in C, then check ASCII boundaries.
            latin = "abcdefghijklmnopqrstuvwxyz0123456789"
            def match(v):
                for w in short:
                    i = v.find(w)
                    while i>=0:
                        end = i+len(w)
                        if (not i or v[i-1] not in latin) and (end==len(v) or v[end] not in latin):
                            return True
                        i = v.find(w,i+1)
                return any(w in v for w in terms)
            if field:
                return {pid for pid,r in rows.items() if match(r[field])}
            return {pid for pid,r in rows.items() if match(r["_all"] if "_all" in r else
                    "\n".join(v for v in r.values() if isinstance(v,str)))}
    if field:
        if field=="doi":
            words=[re.sub(r"^https?://(?:dx\.)?doi\.org/","",w) for w in words]
        if field=="author":
            # Accept "First Last" and the bibliographic form "Last, First".
            def match(value):
                for name in value.splitlines():
                    if any(w in name for w in words):
                        return True
                    if "," in name:
                        surname,first=name.split(",",1)
                        if (" ".join([first.strip(),surname.strip()])) in words:
                            return True
                return False
            return {pid for pid,r in rows.items() if match(r[field])}
        return {pid for pid,r in rows.items() if any(w in r[field] for w in words)}
    return {pid for pid,r in rows.items()
            if (any(w in r["_all"] for w in words) if "_all" in r else
                any(w in value for k,value in r.items() if k!="has_si" for w in words))}
