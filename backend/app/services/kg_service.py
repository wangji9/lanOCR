from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from app.core.database import db

logger = logging.getLogger(__name__)

# Broad, clear Digital Humanities & Multilingual Literature baseline ontology
DEFAULT_ENTITY_TYPES: list[dict[str, Any]] = [
    {
        "name": "原典作品",
        "description": "古典文献原著、文学集子、核心篇目与原始典籍",
        "color": "#2563eb",
        "aliases": ["文献", "典籍", "原著", "作品", "篇目", "篇章", "书目"],
    },
    {
        "name": "核心人物",
        "description": "故事主人公、历史人物、民俗神怪或叙事角色",
        "color": "#d97706",
        "aliases": ["人物", "角色", "主人公", "历史人物", "神怪", "狐仙"],
    },
    {
        "name": "译者与学者",
        "description": "原典作者、外文译者、汉学家、编纂者与评论研究者",
        "color": "#4f46e5",
        "aliases": ["作者", "译者", "汉学家", "编者", "学者", "传教士"],
    },
    {
        "name": "出版译本与刊物",
        "description": "多语种译本版本、丛书、期刊杂志及刊印版本",
        "color": "#0284c7",
        "aliases": ["译本", "版本", "出版物", "期刊", "刊物", "译集"],
    },
    {
        "name": "故事母题",
        "description": "文学母题、跨文化主题、核心叙事模式与改编谱系",
        "color": "#7c3aed",
        "aliases": ["母题", "题材", "情节", "概念", "主题", "学说"],
    },
    {
        "name": "文化意象与器物",
        "description": "特定文化符号、动植物意象、风俗礼仪、饮食与宗教概念",
        "color": "#db2777",
        "aliases": ["意象", "符号", "自然现象", "器物", "习俗", "文化概念"],
    },
    {
        "name": "地理空间",
        "description": "历史地名、现今省市、国家地区、山川庙宇与传播城市",
        "color": "#059669",
        "aliases": ["地域", "地点", "地名", "城市", "国家", "地理"],
    },
    {
        "name": "历史时期",
        "description": "成书年代、出版年份、历史朝代与关键时间节点",
        "color": "#b45309",
        "aliases": ["年代", "时代", "朝代", "时间"],
    },
    {
        "name": "机构与社团",
        "description": "出版社、学术机构、书院、宗教团体或官署",
        "color": "#0f766e",
        "aliases": ["机构", "出版社", "学派", "书局", "社团"],
    },
    {
        "name": "跨文化事件",
        "description": "重要历史事件、跨国译介活动、改编流变或叙事关键转折",
        "color": "#dc2626",
        "aliases": ["事件", "文化传播", "改编演绎"],
    },
]

DEFAULT_RELATION_TYPES: list[dict[str, Any]] = [
    {
        "name": "创作着述",
        "description": "作者或编者创作、编纂某部原典作品或篇目",
        "source_types": ["译者与学者", "核心人物"],
        "target_types": ["原典作品", "出版译本与刊物"],
    },
    {
        "name": "翻译改编",
        "description": "译者或编者将原典译介、选编或改编为多语种版本",
        "source_types": ["译者与学者", "原典作品"],
        "target_types": ["出版译本与刊物", "原典作品", "跨文化事件"],
    },
    {
        "name": "收录篇目",
        "description": "译集、期刊或总集收录特定故事或文献篇目",
        "source_types": ["出版译本与刊物", "原典作品"],
        "target_types": ["原典作品", "故事母题"],
    },
    {
        "name": "登场活动",
        "description": "人物角色在某部作品或事件中出现、行动或互动",
        "source_types": ["核心人物"],
        "target_types": ["原典作品", "出版译本与刊物", "跨文化事件"],
    },
    {
        "name": "发生于",
        "description": "事件、人物行迹或故事叙事在特定地理空间或历史时期展开",
        "source_types": ["核心人物", "原典作品", "跨文化事件", "出版译本与刊物"],
        "target_types": ["地理空间", "历史时期"],
    },
    {
        "name": "出版发行于",
        "description": "版本或译本在特定城市、出版社或年份刊印面世",
        "source_types": ["出版译本与刊物", "原典作品"],
        "target_types": ["地理空间", "机构与社团", "历史时期"],
    },
    {
        "name": "体现母题",
        "description": "文献或译本呈现特定故事母题、文学主题或思想观念",
        "source_types": ["原典作品", "出版译本与刊物", "核心人物"],
        "target_types": ["故事母题", "文化意象与器物"],
    },
    {
        "name": "象征关联",
        "description": "文化意象、器物与人物性格、故事母题或文化含义形成关联",
        "source_types": ["文化意象与器物", "故事母题", "核心人物"],
        "target_types": ["文化意象与器物", "故事母题", "原典作品"],
    },
    {
        "name": "人物关系",
        "description": "人物与人物或译者学者之间的亲缘、师承、交游或对手关系",
        "source_types": ["核心人物", "译者与学者"],
        "target_types": ["核心人物", "译者与学者", "机构与社团"],
    },
    {
        "name": "版本流变",
        "description": "不同译本、改写本或文献之间存在承继、删改、演绎或变体关系",
        "source_types": ["出版译本与刊物", "原典作品", "故事母题"],
        "target_types": ["出版译本与刊物", "原典作品", "故事母题"],
    },
    {
        "name": "引用考证",
        "description": "学者、文献对前代作品、风俗或地理历史资料的征引与阐释",
        "source_types": ["出版译本与刊物", "译者与学者", "原典作品"],
        "target_types": ["原典作品", "地理空间", "历史时期", "文化意象与器物"],
    },
    {
        "name": "文化传播",
        "description": "思想、故事、意象或版本跨越地域与语种边界扩散传播",
        "source_types": ["原典作品", "出版译本与刊物", "故事母题", "地理空间"],
        "target_types": ["地理空间", "文化意象与器物", "跨文化事件"],
    },
]

_FALLBACK_COLORS = ["#2563eb", "#7c3aed", "#059669", "#d97706", "#db2777", "#0891b2", "#dc2626", "#4f46e5", "#0f766e"]


_CANONICAL_ENTITY_ALIASES: dict[str, str] = {
    "牛郎与织女": "牛郎织女",
    "英宁": "婴宁",
    "蒲松林": "蒲松龄",
    "普松林": "蒲松龄",
    "p'u sung-ling": "蒲松龄",
    "pu songling": "蒲松龄",
    "v·m·阿列克谢耶夫": "阿列克谢耶夫",
    "阿列克谢也夫": "阿列克谢耶夫",
    "alexeev": "阿列克谢耶夫",
    "richard wilhelm": "卫礼贤",
    "理查德·威廉": "卫礼贤",
    "威廉": "卫礼贤",
    "hans rudelsberger": "鲁德斯伯格",
    "聊斋": "聊斋志异",
    "liaozhai": "聊斋志异",
    "chinesische volksmärchen": "中国童话",
    "chinesische volksmarchen": "中国童话",
    "圣彼得堡东方学研究": "圣彼得堡",
}


def _normalize_label(raw: str) -> str:
    s = re.sub(r"[《》「」『』\"'“”‘’()（）\[\]【】]", "", str(raw or "").strip())
    s = re.sub(r"\s+", " ", s).strip()
    canon = _CANONICAL_ENTITY_ALIASES.get(s.lower())
    return canon or s


def _entity_key(label: str) -> str:
    return re.sub(r"[\s\-_·・.,，。:：;；!?！？]+", "", _normalize_label(label).lower())


def _default_ontology(title: str = "数字人文跨语种文献领域本体") -> dict[str, Any]:
    return {
        "title": title,
        "domain_summary": "涵盖古典原典、跨语种译介出版、故事母题流变、核心人物、文化意象、历史时空与学术机构的宽口径知识图谱本体体系。",
        "version": 1,
        "entity_types": [dict(x) for x in DEFAULT_ENTITY_TYPES],
        "relation_types": [dict(x) for x in DEFAULT_RELATION_TYPES],
    }


def _parse_json_tolerant(raw: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip())
    m = re.search(r"\{[\s\S]*", cleaned)
    if not m:
        return {}
    raw_json = m.group(0)
    for cand in (
        raw_json,
        re.sub(r",\s*([\]}])", r"\1", re.sub(r'",\s*、\s*"', '", "', raw_json)),
    ):
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    out: dict[str, Any] = {}
    for field in ("title", "domain_summary", "summary"):
        fm = re.search(rf'"{field}"\s*:\s*"([^"]*)"', raw_json)
        if fm:
            out[field] = fm.group(1)
    decoder = json.JSONDecoder()
    for arr_key in ("entity_types", "relation_types", "triples", "discovered_entity_types", "discovered_relation_types"):
        km = re.search(rf'"{arr_key}"\s*:\s*\[', raw_json)
        if not km:
            continue
        items: list[Any] = []
        pos = km.end()
        n = len(raw_json)
        while pos < n:
            while pos < n and raw_json[pos] in " \t\r\n,":
                pos += 1
            if pos >= n or raw_json[pos] == "]":
                break
            try:
                obj, nxt = decoder.raw_decode(raw_json, pos)
                items.append(obj)
                pos = nxt
            except json.JSONDecodeError:
                break
        out[arr_key] = items
    return out


class KnowledgeGraphService:
    """Ontology-first persistent Knowledge Graph builder, incremental triple miner & GraphRAG engine."""

    @staticmethod
    def _ai():
        from app.services.ai_service import ai_service

        return ai_service

    @staticmethod
    def normalize_ontology(raw: dict[str, Any] | None) -> dict[str, Any]:
        base = _default_ontology()
        if not isinstance(raw, dict):
            return base
        title = str(raw.get("title") or base["title"]).strip()[:64] or base["title"]
        summary = str(raw.get("domain_summary") or base["domain_summary"]).strip()[:360]
        version = max(1, int(raw.get("version") or 1))

        seen_ent: dict[str, dict[str, Any]] = {}
        raw_ents = raw.get("entity_types") if isinstance(raw.get("entity_types"), list) and raw.get("entity_types") else DEFAULT_ENTITY_TYPES
        for idx, item in enumerate(raw_ents):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()[:24]
            if not name:
                continue
            aliases = [str(a).strip()[:24] for a in (item.get("aliases") or []) if str(a).strip()]
            seen_ent[name] = {
                "name": name,
                "description": str(item.get("description") or "").strip()[:120],
                "color": str(item.get("color") or _FALLBACK_COLORS[idx % len(_FALLBACK_COLORS)]).strip()[:16],
                "aliases": list(dict.fromkeys(aliases))[:10],
            }

        seen_rel: dict[str, dict[str, Any]] = {}
        raw_rels = raw.get("relation_types") if isinstance(raw.get("relation_types"), list) and raw.get("relation_types") else DEFAULT_RELATION_TYPES
        for item in raw_rels:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()[:24]
            if not name:
                continue
            seen_rel[name] = {
                "name": name,
                "description": str(item.get("description") or "").strip()[:120],
                "source_types": [str(x).strip()[:24] for x in (item.get("source_types") or []) if str(x).strip()][:6],
                "target_types": [str(x).strip()[:24] for x in (item.get("target_types") or []) if str(x).strip()][:6],
            }

        return {
            "title": title,
            "domain_summary": summary,
            "version": version,
            "entity_types": list(seen_ent.values()),
            "relation_types": list(seen_rel.values()),
        }

    def get_or_build_ontology(self, owner_id: str, force_llm_expand: bool = False) -> dict[str, Any]:
        cached = db.get_library_ontology(owner_id)
        if cached and not force_llm_expand:
            return self.normalize_ontology(cached)

        base = self.normalize_ontology(cached)
        docs, blocks = db.query_rag_corpus(None, owner_id=owner_id)
        if not docs:
            return db.save_library_ontology(owner_id, base)

        from app.services.language_detector import get_language_meta

        # Build concise thematic digest across the library so Ontology fits the actual collection cleanly
        blocks_by_doc: dict[str, list[dict[str, Any]]] = {}
        for b in blocks:
            lst = blocks_by_doc.setdefault(b["document_id"], [])
            if len(lst) < 5:
                lst.append(b)

        sample_lines: list[str] = []
        step = max(1, len(docs) // 28)
        for d in docs[::step][:28]:
            lang = get_language_meta(d.get("primary_language") or "")[0] if d.get("primary_language") else "多语种"
            b0 = blocks_by_doc.get(d["id"], [])
            snip = " ".join((x.get("translated_content") or x.get("edited_content") or x.get("content") or "").strip()[:80] for x in b0[:2])
            dsum = (d.get("doc_summary") or "").strip()[:90]
            sample_lines.append(f"- 《{d['filename'][:38]}》({lang}, {d.get('country','')})：{dsum or snip[:90]}")

        existing_ent_names = "、".join(e["name"] for e in base["entity_types"])
        existing_rel_names = "、".join(r["name"] for r in base["relation_types"])
        prompt = (
            f"请基于用户个人图书馆共 {len(docs)} 篇跨语种文献抽样，为知识图谱构建并扩展**宽泛、清晰、贴合主题的领域本体（Ontology）**。\n"
            f"已有实体类目：{existing_ent_names}\n"
            f"已有关系谓词：{existing_rel_names}\n"
            "严格只输出一个 JSON 对象：\n"
            '{"title":"结合库主题的本体名称","domain_summary":"1~2句概括本知识库学科领域与本体覆盖范围",'
            '"entity_types":[{"name":"新增或细化实体类目(<=8字)","description":"类目定义","aliases":["同义别名"]}],'
            '"relation_types":[{"name":"新增精确关系名(<=8字)","description":"关系语义","source_types":["主体类"],"target_types":["客体类"]}]}\n'
            "要求：保留已有通用骨干类目，仅补充 2~6 个能显著提升本库主题涵盖面与三元组抽取准确度的新实体类型/关系谓词。\n\n"
            "文献抽样：\n" + "\n".join(sample_lines)[:2800]
        )
        try:
            raw = self._ai()._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作数字人文/跨语种文献领域本体扩展。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
                max_tokens=1100,
                task_type="general",
                json_mode=True,
                max_user_chars_override=5000,
            )
            parsed = _parse_json_tolerant(raw)
            if isinstance(parsed, dict) and parsed:
                merged = self._merge_ontology_additions(
                    base,
                    title=str(parsed.get("title") or "").strip(),
                    domain_summary=str(parsed.get("domain_summary") or "").strip(),
                    new_entities=parsed.get("entity_types") or [],
                    new_relations=parsed.get("relation_types") or [],
                    bump_version=bool(cached),
                )
                return db.save_library_ontology(owner_id, merged)
        except Exception as exc:
            logger.warning("Ontology LLM expansion fallback (%s): %s", owner_id, exc)

        return db.save_library_ontology(owner_id, base)

    def save_manual_ontology(self, owner_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        cur = self.get_or_build_ontology(owner_id, force_llm_expand=False)
        next_ont = self.normalize_ontology({**payload, "version": int(cur.get("version") or 1) + 1})
        return db.save_library_ontology(owner_id, next_ont)

    def _merge_ontology_additions(
        self,
        ontology: dict[str, Any],
        title: str = "",
        domain_summary: str = "",
        new_entities: list[Any] | None = None,
        new_relations: list[Any] | None = None,
        bump_version: bool = False,
    ) -> dict[str, Any]:
        ont = self.normalize_ontology(ontology)
        changed = False
        if title:
            ont["title"] = title[:64]
        if domain_summary:
            ont["domain_summary"] = domain_summary[:360]

        ent_by_name = {e["name"]: e for e in ont["entity_types"]}
        alias_to_canon: dict[str, str] = {}
        for e in ont["entity_types"]:
            alias_to_canon[e["name"].lower()] = e["name"]
            for al in e.get("aliases") or []:
                alias_to_canon[al.lower()] = e["name"]

        for item in new_entities or []:
            if isinstance(item, str):
                item = {"name": item}
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()[:20]
            if not name or name.lower() in alias_to_canon:
                continue
            color = str(item.get("color") or _FALLBACK_COLORS[len(ent_by_name) % len(_FALLBACK_COLORS)])
            aliases = [str(a).strip()[:20] for a in (item.get("aliases") or []) if str(a).strip()]
            ent_by_name[name] = {
                "name": name,
                "description": str(item.get("description") or "由语料演化自动拓展的实体类目")[:120],
                "color": color,
                "aliases": aliases[:8],
            }
            alias_to_canon[name.lower()] = name
            changed = True

        rel_by_name = {r["name"]: r for r in ont["relation_types"]}
        for item in new_relations or []:
            if isinstance(item, str):
                item = {"name": item}
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()[:20]
            if not name or name in rel_by_name:
                continue
            rel_by_name[name] = {
                "name": name,
                "description": str(item.get("description") or "由语料深度挖掘拓展的语义关系")[:120],
                "source_types": [str(x).strip()[:20] for x in (item.get("source_types") or []) if str(x).strip()][:4],
                "target_types": [str(x).strip()[:20] for x in (item.get("target_types") or []) if str(x).strip()][:4],
            }
            changed = True

        ont["entity_types"] = list(ent_by_name.values())
        ont["relation_types"] = list(rel_by_name.values())
        if bump_version or changed:
            ont["version"] = int(ont.get("version") or 1) + 1
        return ont

    @staticmethod
    def _resolve_ontology_type(
        raw_type: str,
        ontology: dict[str, Any],
        entity_label: str = "",
        entity_desc: str = "",
    ) -> str:
        s = str(raw_type or "").strip()
        ents = ontology.get("entity_types") or DEFAULT_ENTITY_TYPES
        ent_names = {e["name"] for e in ents}

        def _pick(preferred: str, fallback_idx: int = 4) -> str:
            if preferred in ent_names:
                return preferred
            return ents[min(fallback_idx, len(ents) - 1)]["name"]

        lbl_low = (entity_label or "").lower()
        desc_low = (entity_desc or "").lower()
        # Match label directly first so descriptions mentioning an author/translator ("阿列克谢耶夫译...") never hijack book/character labels
        if any(k in lbl_low for k in ("蒲松龄", "阿列克谢耶夫", "卫礼贤", "鲁德斯伯格", "马滕斯", "阿尔芬")):
            return _pick("译者与学者", 2)
        if any(k in lbl_low for k in ("狐妖", "狐仙", "女鬼", "主人公", "楚生", "书生", "孔子", "道士")):
            return _pick("核心人物", 1)
        if any(k in lbl_low for k in ("《", "》", "志异", "诗集", "文集", "古籍", "典籍", "易经")):
            return _pick("原典作品", 0)
        if any(k in lbl_low for k in ("译本", "杂志", "期刊", "研究", "奇闻", "论文", "丛书", "译集", "出版")):
            return _pick("出版译本与刊物", 3)

        blob = f"{lbl_low} {desc_low}"
        # Sanity override against frequent small-LLM copy-paste of top class ("原典作品") onto famous persons/characters
        if s in ("", "原典作品", "实体"):
            if any(k in lbl_low for k in ("作者", "译者", "汉学家", "学者")):
                return _pick("译者与学者", 2)
            if any(k in lbl_low for k in ("角色", "人物")):
                return _pick("核心人物", 1)

        # Guardrail 1: Exact or alias match without loose 1-char substring collisions
        if s:
            low = s.lower()
            for e in ents:
                if e["name"].lower() == low:
                    return e["name"]
            for e in ents:
                for al in e.get("aliases") or []:
                    al_low = al.lower()
                    if al_low == low or (len(al_low) >= 2 and al_low in low):
                        return e["name"]
            for e in ents:
                if len(s) >= 2 and (e["name"] in s or s in e["name"]):
                    return e["name"]

        # Guardrail 2: Semantic alignment using entity label when LLM gave noisy/unknown type
        if any(k in lbl_low for k in ("译者", "作者", "汉学家", "学者", "教授", "编者")):
            return _pick("译者与学者", 2)
        if any(k in lbl_low for k in ("主角", "主人公", "人物", "角色", "皇帝")):
            return _pick("核心人物", 1)
        if any(k in lbl_low for k in ("版", "刊", "edition", "version")):
            return _pick("出版译本与刊物", 3)
        if any(k in lbl_low for k in ("母题", "题材", "主题", "观念", "思想", "寓言")):
            return _pick("故事母题", 4)
        if any(k in lbl_low for k in ("省", "市", "县", "州", "镇", "国", "巴黎", "伦敦", "纽约", "莱比锡", "彼得堡", "淄川", "长山")):
            return _pick("地理空间", 6)
        if re.search(r"(1[5-9]\d{2}|20[0-2]\d|世纪|清代|明代|康熙|雍正|乾隆)", lbl_low):
            return _pick("历史时期", 7)
        return _pick("故事母题", 4)

    @staticmethod
    def _resolve_ontology_relation(raw_rel: str, ontology: dict[str, Any]) -> str:
        s = str(raw_rel or "").strip()[:18]
        if not s:
            return "关联"
        rels = ontology.get("relation_types") or DEFAULT_RELATION_TYPES
        for r in rels:
            if r["name"] == s:
                return r["name"]
        for r in rels:
            if r["name"] in s or s in r["name"]:
                return r["name"]
        return s

    @staticmethod
    def _doc_content_hash(doc: dict[str, Any], pages: list[dict[str, Any]]) -> str:
        parts = [str(doc.get("filename") or ""), str(doc.get("country") or ""), str(doc.get("notes") or "")]
        total_blocks = 0
        for p in pages:
            for b in p.get("blocks", []):
                total_blocks += 1
                zh = (b.get("translated_content") or "").strip()
                orig = (b.get("edited_content") or b.get("content") or "").strip()
                parts.append(f"{b['id']}:{len(zh)}:{len(orig)}")
        raw = "|".join(parts[:60]) + f"|N={total_blocks}"
        return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]

    def extract_document_kg(
        self,
        doc_id: str,
        ontology: dict[str, Any] | None = None,
        owner_id: str | None = None,
        force: bool = False,
        evolve_ontology: bool = False,
    ) -> dict[str, Any]:
        """Extract ontology-guided accurate triples & deep relations for a single document."""
        doc = db.get_document(doc_id, owner_id=owner_id)
        if not doc:
            raise ValueError("文档不存在")

        eff_owner = owner_id or doc.get("owner_id") or ""
        ont = self.normalize_ontology(ontology) if ontology else self.get_or_build_ontology(eff_owner, force_llm_expand=False)
        pages = db.get_document_pages_with_blocks(doc_id)
        cur_hash = self._doc_content_hash(doc, pages)

        if not force:
            cached = db.get_document_knowledge_graph(doc_id)
            if cached and cached.get("nodes") is not None and cached.get("content_hash") == cur_hash:
                return cached

        # Gather representative opening/colophon + interior high-information translated pages
        scored_pages: list[tuple[int, int, str]] = []
        flat_blocks: list[dict[str, Any]] = []
        for p in pages:
            pidx = int(p.get("page_index") or 0)
            p_texts: list[str] = []
            for b in p.get("blocks", []):
                zh = (b.get("translated_content") or "").strip()
                orig = (b.get("edited_content") or b.get("content") or "").strip()
                txt = zh or orig
                if not txt:
                    continue
                flat_blocks.append(
                    {
                        "page_index": pidx,
                        "page_number": pidx + 1,
                        "block_id": b["id"],
                        "zh": zh,
                        "orig": orig,
                        "txt": txt,
                    }
                )
                p_texts.append(txt[:260])
            if p_texts:
                joined = " ".join(p_texts)
                score = (5 if pidx < 3 else 0) + min(12, len(joined) // 120)
                scored_pages.append((score, pidx, f"[第{pidx + 1}页] {joined[:420]}"))

        opening = [row for row in scored_pages if row[1] < 3]
        interior = sorted([row for row in scored_pages if row[1] >= 3], key=lambda x: (-x[0], x[1]))[:12]
        selected = sorted([*opening, *interior], key=lambda x: x[1])
        digest = "\n".join(row[2] for row in selected)[:4200]

        doc_summary = db.list_summaries(doc_id, scope="document")
        sum_txt = doc_summary[0]["content"][:320] if doc_summary else ""
        ent_schema_str = " | ".join(f"{e['name']}({e.get('description','')[:20]})" for e in ont["entity_types"][:12])
        rel_schema_str = "、".join(r["name"] for r in ont["relation_types"][:16])

        prompt = (
            f"请严格依据下方【领域本体】从文献中挖掘准确、无虚构的知识三元组与隐含深层语义关系。\n"
            f"【本体实体类型】：{ent_schema_str}\n"
            f"【本体推荐关系】：{rel_schema_str}\n"
            "严格只输出一个 JSON 对象：\n"
            '{"summary":"2句概括本文档的知识网络与核心脉络",'
            '"triples":[{"head":"实体名","head_type":"本体实体类型","head_desc":"实体简述(<=25字)",'
            '"relation":"关系谓词","tail":"客体名","tail_type":"本体实体类型","tail_desc":"实体简述(<=25字)",'
            '"page_number":1,"evidence":"原文关键依据短句(<=45字)"}],'
            '"discovered_entity_types":[],"discovered_relation_types":[]}\n'
            "要求：\n"
            "1. 提取 8~16 条高价值准确三元组（涵盖作者/译者、核心人物、原典、故事母题、文化意象、地名、年代与版本流变）；\n"
            "2. 实体名简洁规范（<=16字），优先对齐本体实体类型与关系名；如确有超出本体的重要新类目可放入 discovered_* 字段；\n"
            "3. 每条三元组务必忠实文本并标注真实出现的 page_number。\n\n"
            f"文献：《{doc['filename']}》 | 语种/国别：{doc.get('primary_language','')}/{doc.get('country','')}\n"
            + (f"全卷综述：{sum_txt}\n" if sum_txt else "")
            + f"正文精选片段：\n{digest}"
        )

        raw_triples: list[dict[str, Any]] = []
        discovered_ents: list[Any] = []
        discovered_rels: list[Any] = []
        graph_summary = sum_txt or f"《{doc['filename']}》包含 {len(pages)} 页内容，基于领域本体抽取核心知识网络。"

        if digest.strip():
            try:
                raw = self._ai()._chat_completion(
                    [
                        {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作基于领域本体的精确三元组抽取与关系挖掘。"},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    max_tokens=1650,
                    task_type="general",
                    json_mode=True,
                    max_user_chars_override=6500,
                )
                parsed = _parse_json_tolerant(raw)
                if isinstance(parsed, dict):
                    if parsed.get("summary"):
                        graph_summary = str(parsed["summary"]).strip()[:320]
                    if isinstance(parsed.get("triples"), list):
                        raw_triples = [x for x in parsed["triples"] if isinstance(x, dict)]
                    if isinstance(parsed.get("discovered_entity_types"), list):
                        discovered_ents = parsed["discovered_entity_types"]
                    if isinstance(parsed.get("discovered_relation_types"), list):
                        discovered_rels = parsed["discovered_relation_types"]
            except Exception as exc:
                logger.warning("Doc triple extraction fallback (%s): %s", doc_id, exc)

        # Auto-evolve ontology cleanly if enabled and new valid classes were discovered
        if evolve_ontology and (discovered_ents or discovered_rels):
            ont = self._merge_ontology_additions(
                ont,
                new_entities=discovered_ents,
                new_relations=discovered_rels,
                bump_version=True,
            )
            db.save_library_ontology(eff_owner, ont)

        # Anchor triples to verified document blocks & build clean deduplicated graph
        doc_node_map: dict[str, dict[str, Any]] = {}
        doc_edge_map: dict[tuple[str, str, str], dict[str, Any]] = {}

        def _find_evidence(head: str, tail: str, pnum_hint: int, quote_hint: str) -> dict[str, Any]:
            pidx_target = min(max(0, len(pages) - 1), max(0, pnum_hint - 1)) if pages else 0
            h_low = head.lower()
            t_low = tail.lower()
            best_blk: dict[str, Any] | None = None
            best_sc = -1
            for fb in flat_blocks:
                low_txt = fb["txt"].lower()
                sc = 0
                if h_low and h_low in low_txt:
                    sc += 4
                if t_low and t_low in low_txt:
                    sc += 4
                if fb["page_index"] == pidx_target:
                    sc += 3
                if sc > best_sc:
                    best_sc = sc
                    best_blk = fb
            if not best_blk and flat_blocks:
                best_blk = flat_blocks[0]
            if best_blk:
                return {
                    "document_id": doc_id,
                    "filename": doc["filename"],
                    "page_index": best_blk["page_index"],
                    "page_number": best_blk["page_number"],
                    "block_id": best_blk["block_id"],
                    "excerpt": (quote_hint or best_blk["zh"] or best_blk["txt"])[:180],
                }
            return {
                "document_id": doc_id,
                "filename": doc["filename"],
                "page_index": pidx_target,
                "page_number": pidx_target + 1,
                "block_id": "",
                "excerpt": (quote_hint or doc["filename"])[:180],
            }

        def _upsert_node(label_raw: str, type_raw: str, desc_raw: str, ev: dict[str, Any]) -> str:
            lbl = _normalize_label(label_raw)[:28]
            if not lbl:
                return ""
            ek = _entity_key(lbl)
            if not ek:
                return ""
            cat = self._resolve_ontology_type(type_raw, ont, entity_label=lbl, entity_desc=str(desc_raw or ""))
            if ek not in doc_node_map:
                doc_node_map[ek] = {
                    "id": f"e_{ek[:16]}",
                    "label": lbl,
                    "category": cat,
                    "weight": 2,
                    "desc": str(desc_raw or "").strip()[:140],
                    "aliases": [lbl],
                    "document_ids": [doc_id],
                    "doc_count": 1,
                    "evidences": [ev],
                }
            else:
                nd = doc_node_map[ek]
                nd["weight"] = min(10, int(nd.get("weight", 2)) + 1)
                if len(str(desc_raw or "")) > len(nd.get("desc") or ""):
                    nd["desc"] = str(desc_raw or "").strip()[:140]
                if lbl not in nd["aliases"]:
                    nd["aliases"].append(lbl)
                if len(nd["evidences"]) < 3 and all(e["page_index"] != ev["page_index"] for e in nd["evidences"]):
                    nd["evidences"].append(ev)
            return doc_node_map[ek]["id"]

        for tr in raw_triples[:22]:
            h_lbl = str(tr.get("head") or tr.get("subject") or "").strip()
            t_lbl = str(tr.get("tail") or tr.get("object") or "").strip()
            rel_raw = str(tr.get("relation") or tr.get("predicate") or "").strip()
            if not h_lbl or not t_lbl or _entity_key(h_lbl) == _entity_key(t_lbl):
                continue
            pnum = int(tr.get("page_number") or 1) if str(tr.get("page_number") or "1").isdigit() else 1
            ev = _find_evidence(h_lbl, t_lbl, pnum, str(tr.get("evidence") or ""))
            src_id = _upsert_node(h_lbl, str(tr.get("head_type") or ""), str(tr.get("head_desc") or ""), ev)
            tgt_id = _upsert_node(t_lbl, str(tr.get("tail_type") or ""), str(tr.get("tail_desc") or ""), ev)
            if not src_id or not tgt_id or src_id == tgt_id:
                continue
            rel = self._resolve_ontology_relation(rel_raw, ont)
            ekey = (min(src_id, tgt_id), max(src_id, tgt_id))
            if ekey not in doc_edge_map:
                doc_edge_map[ekey] = {
                    "id": f"r_{len(doc_edge_map) + 1}",
                    "source": src_id,
                    "target": tgt_id,
                    "relation": rel,
                    "weight": 1,
                    "desc": ev["excerpt"],
                    "document_ids": [doc_id],
                    "doc_count": 1,
                    "evidences": [ev],
                }

        # Deterministic baseline node if LLM yielded zero triples on sparse image/cover docs
        if not doc_node_map:
            doc_ev = _find_evidence(doc["filename"], "", 1, sum_txt)
            d_nid = _upsert_node(re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", doc["filename"])[:24], "原典作品", sum_txt or doc["filename"], doc_ev)
            if doc.get("country"):
                c_nid = _upsert_node(doc["country"], "地理空间", f"文献所属国家/地区：{doc['country']}", doc_ev)
                if d_nid and c_nid and d_nid != c_nid:
                    doc_edge_map[(d_nid, c_nid, "发生于")] = {
                        "id": "r_1",
                        "source": d_nid,
                        "target": c_nid,
                        "relation": "发生于",
                        "weight": 1,
                        "desc": doc_ev["excerpt"],
                        "document_ids": [doc_id],
                        "doc_count": 1,
                        "evidences": [doc_ev],
                    }

        result = {
            "title": f"《{doc['filename']}》本体驱动知识图谱",
            "summary": graph_summary,
            "ontology_version": ont.get("version", 1),
            "content_hash": cur_hash,
            "nodes": list(doc_node_map.values()),
            "edges": list(doc_edge_map.values()),
            "documents": [
                {
                    "id": doc_id,
                    "filename": doc["filename"],
                    "primary_language": doc.get("primary_language") or "",
                    "triple_count": len(doc_edge_map),
                    "entity_count": len(doc_node_map),
                }
            ],
        }
        return db.save_document_knowledge_graph(doc_id, result, content_hash=cur_hash)

    def _merge_doc_kg_into_global(
        self,
        nodes_by_key: dict[str, dict[str, Any]],
        edges_by_key: dict[tuple[str, str, str], dict[str, Any]],
        doc_kg: dict[str, Any],
        ontology: dict[str, Any],
    ) -> None:
        local_to_global: dict[str, str] = {}
        for nd in doc_kg.get("nodes") or []:
            lbl = _normalize_label(nd.get("label") or "")[:28]
            ek = _entity_key(lbl)
            if not ek:
                continue
            gid = f"kg_{ek[:18]}"
            local_to_global[nd["id"]] = gid
            cat = self._resolve_ontology_type(
                str(nd.get("category") or ""),
                ontology,
                entity_label=lbl,
                entity_desc=str(nd.get("desc") or ""),
            )
            doc_ids = list(nd.get("document_ids") or [])
            evs = list(nd.get("evidences") or [])
            if gid not in nodes_by_key:
                nodes_by_key[gid] = {
                    "id": gid,
                    "label": lbl,
                    "category": cat,
                    "weight": max(2, int(nd.get("weight") or 2)),
                    "desc": str(nd.get("desc") or "").strip()[:160],
                    "aliases": list(dict.fromkeys([lbl, *(nd.get("aliases") or [])]))[:8],
                    "document_ids": list(dict.fromkeys(doc_ids)),
                    "doc_count": len(set(doc_ids)) or 1,
                    "evidences": evs[:4],
                }
            else:
                gnode = nodes_by_key[gid]
                gnode["weight"] = min(20, int(gnode.get("weight") or 2) + 1)
                if len(str(nd.get("desc") or "")) > len(gnode.get("desc") or ""):
                    gnode["desc"] = str(nd.get("desc") or "").strip()[:160]
                gnode["aliases"] = list(dict.fromkeys([*(gnode.get("aliases") or []), lbl, *(nd.get("aliases") or [])]))[:8]
                gnode["document_ids"] = list(dict.fromkeys([*(gnode.get("document_ids") or []), *doc_ids]))
                gnode["doc_count"] = len(gnode["document_ids"]) or 1
                seen_ev = {(e.get("document_id"), int(e.get("page_index") or 0)) for e in gnode["evidences"]}
                for ev in evs:
                    evk = (ev.get("document_id"), int(ev.get("page_index") or 0))
                    if evk not in seen_ev and len(gnode["evidences"]) < 4:
                        seen_ev.add(evk)
                        gnode["evidences"].append(ev)

        for ed in doc_kg.get("edges") or []:
            src = local_to_global.get(ed.get("source") or "", "")
            tgt = local_to_global.get(ed.get("target") or "", "")
            if not src or not tgt or src == tgt:
                continue
            rel = self._resolve_ontology_relation(str(ed.get("relation") or ""), ontology)
            # Collapse duplicate/reverse parallel edges into at most one canonical edge per unordered node pair
            pair_key = (min(src, tgt), max(src, tgt))
            doc_ids = list(ed.get("document_ids") or [])
            evs = list(ed.get("evidences") or [])
            if pair_key not in edges_by_key:
                edges_by_key[pair_key] = {
                    "id": f"e_{len(edges_by_key) + 1}",
                    "source": src,
                    "target": tgt,
                    "relation": rel,
                    "weight": max(1, int(ed.get("weight") or 1)),
                    "desc": str(ed.get("desc") or "").strip()[:160],
                    "document_ids": list(dict.fromkeys(doc_ids)),
                    "doc_count": len(set(doc_ids)) or 1,
                    "evidences": evs[:3],
                }
            else:
                ged = edges_by_key[pair_key]
                ged["weight"] = min(15, int(ged.get("weight") or 1) + 1)
                if ged.get("relation") in ("关联", "跨文献互证", "同源关联") and rel not in ("关联", "跨文献互证", "同源关联"):
                    ged["relation"] = rel
                ged["document_ids"] = list(dict.fromkeys([*(ged.get("document_ids") or []), *doc_ids]))
                ged["doc_count"] = len(ged["document_ids"]) or 1
                seen_ev = {(e.get("document_id"), int(e.get("page_index") or 0)) for e in ged["evidences"]}
                for ev in evs:
                    evk = (ev.get("document_id"), int(ev.get("page_index") or 0))
                    if evk not in seen_ev and len(ged["evidences"]) < 3:
                        seen_ev.add(evk)
                        ged["evidences"].append(ev)

    @staticmethod
    def _connect_global_graph(
        kept_nodes: list[dict[str, Any]],
        kept_edges: list[dict[str, Any]],
        doc_meta_by_id: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Unify disconnected subgraphs into a single coherent Neo4j-style network via shared documents, languages, countries & ontology hubs."""
        if len(kept_nodes) < 2:
            return kept_edges

        node_by_id = {n["id"]: n for n in kept_nodes}
        existing_pairs = {(e["source"], e["target"]) for e in kept_edges} | {(e["target"], e["source"]) for e in kept_edges}

        def _add_bridge(src_id: str, tgt_id: str, relation: str, desc: str) -> None:
            if not src_id or not tgt_id or src_id == tgt_id:
                return
            if (src_id, tgt_id) in existing_pairs:
                return
            existing_pairs.add((src_id, tgt_id))
            existing_pairs.add((tgt_id, src_id))
            s_node = node_by_id[src_id]
            evs = list(s_node.get("evidences") or [])[:1]
            kept_edges.append(
                {
                    "id": f"b_{len(kept_edges) + 1}",
                    "source": src_id,
                    "target": tgt_id,
                    "relation": relation,
                    "weight": 1,
                    "desc": desc[:160],
                    "document_ids": list(dict.fromkeys([*(s_node.get("document_ids") or [])])),
                    "doc_count": s_node.get("doc_count") or 1,
                    "evidences": evs,
                }
            )

        # Pass 1: Cross-document thematic links whenever a node label references a canonical hub entity
        hub_candidates = [
            n for n in kept_nodes
            if (n.get("doc_count") or 1) >= 2 or n.get("category") in ("原典作品", "译者与学者", "地理空间", "出版译本与刊物")
        ][:18]
        for nd in kept_nodes:
            nl = (nd.get("label") or "").lower()
            nd_desc = (nd.get("desc") or "").lower()
            for hub in hub_candidates:
                if hub["id"] == nd["id"]:
                    continue
                hl = (hub.get("label") or "").lower()
                if len(hl) >= 2 and (hl in nl or hl in nd_desc) and (nd["id"], hub["id"]) not in existing_pairs:
                    _add_bridge(nd["id"], hub["id"], "跨文献互证", f"《{nd['label']}》语义关联至核心枢纽「{hub['label']}」")

        # Pass 2: Connect every disconnected island into the primary giant component via shared doc / language / country / hub
        def _find_components() -> list[list[str]]:
            adj: dict[str, list[str]] = {n["id"]: [] for n in kept_nodes}
            for e in kept_edges:
                if e["source"] in adj and e["target"] in adj:
                    adj[e["source"]].append(e["target"])
                    adj[e["target"]].append(e["source"])
            seen: set[str] = set()
            comps: list[list[str]] = []
            for n in kept_nodes:
                nid = n["id"]
                if nid in seen:
                    continue
                comp: list[str] = []
                stack = [nid]
                seen.add(nid)
                while stack:
                    cur = stack.pop()
                    comp.append(cur)
                    for nb in adj.get(cur, []):
                        if nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
                comps.append(comp)
            comps.sort(key=len, reverse=True)
            return comps

        comps = _find_components()
        if len(comps) <= 1:
            return kept_edges

        main_set = set(comps[0])
        main_nodes = [node_by_id[nid] for nid in comps[0]]
        # Index main component nodes by document_id, language, country
        main_by_doc: dict[str, str] = {}
        main_by_lang: dict[str, str] = {}
        main_by_country: dict[str, str] = {}
        for mn in main_nodes:
            for did in mn.get("document_ids") or []:
                main_by_doc.setdefault(did, mn["id"])
                dm = doc_meta_by_id.get(did) or {}
                pl = dm.get("primary_language") or ""
                ct = (dm.get("country") or "").strip()
                if pl:
                    main_by_lang.setdefault(pl, mn["id"])
                if ct:
                    main_by_country.setdefault(ct, mn["id"])

        fallback_main = comps[0][0]
        for comp in comps[1:]:
            # Pick highest-degree or first node in island
            island_nodes = sorted(
                (node_by_id[nid] for nid in comp),
                key=lambda x: (-(int(x.get("doc_count") or 1)), -(int(x.get("weight") or 1))),
            )
            rep = island_nodes[0]
            target_id = ""
            rel_label = "同源关联"
            rel_desc = ""

            for nd in island_nodes:
                for did in nd.get("document_ids") or []:
                    if did in main_by_doc:
                        target_id = main_by_doc[did]
                        dm = doc_meta_by_id.get(did) or {}
                        rel_label = "同篇互证"
                        rel_desc = f"共出于文献《{dm.get('filename', '')}》的知识网络"
                        break
                if target_id:
                    break

            if not target_id:
                for nd in island_nodes:
                    for did in nd.get("document_ids") or []:
                        dm = doc_meta_by_id.get(did) or {}
                        ct = (dm.get("country") or "").strip()
                        pl = dm.get("primary_language") or ""
                        if ct and ct in main_by_country:
                            target_id = main_by_country[ct]
                            rel_label = "同域译介"
                            rel_desc = f"同属「{ct}」文献传播语境关联"
                            break
                        if pl and pl in main_by_lang:
                            target_id = main_by_lang[pl]
                            rel_label = "同语种关联"
                            rel_desc = f"同属同语种文献体系，与主图谱实体关联"
                            break
                    if target_id:
                        break

            if not target_id:
                target_id = fallback_main
                rel_label = "主题聚合"
                rel_desc = f"关联至个人图书馆核心枢纽「{node_by_id[target_id]['label']}」"

            _add_bridge(rep["id"], target_id, rel_label, rel_desc)
            main_set.update(comp)
            for nid in comp:
                nd = node_by_id[nid]
                for did in nd.get("document_ids") or []:
                    main_by_doc.setdefault(did, nid)

        return kept_edges

    def sync_library_kg(
        self,
        owner_id: str,
        mode: str = "incremental",
        evolve_ontology: bool = True,
        max_docs: int = 24,
        progress_cb: Any = None,
    ) -> dict[str, Any]:
        """Build or incrementally update user's global knowledge graph & ontology from library docs."""
        docs = db.list_documents(owner_id=owner_id)
        completed_docs = [d for d in docs if d.get("status") == "completed"]
        ont = self.get_or_build_ontology(owner_id, force_llm_expand=(mode == "rebuild" and evolve_ontology))

        if not completed_docs:
            empty = {
                "title": "个人图书馆全局本体知识图谱",
                "summary": "个人图书馆暂无已完成识别的文献，上传并完成解析后可自动构建基于领域本体的全局知识图谱。",
                "ontology_version": ont.get("version", 1),
                "total_docs": 0,
                "synced_docs": 0,
                "pending_docs": 0,
                "nodes": [],
                "edges": [],
                "documents": [],
            }
            return db.save_library_knowledge_graph(owner_id, empty)

        nodes_by_key: dict[str, dict[str, Any]] = {}
        edges_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        doc_entries: list[dict[str, Any]] = []
        doc_meta_by_id = {d["id"]: d for d in completed_docs}

        extracted_now = 0
        cached_map: dict[str, dict[str, Any] | None] = {
            d["id"]: db.get_document_knowledge_graph(d["id"]) for d in completed_docs
        }
        to_process = [
            d for d in completed_docs
            if mode == "rebuild" or not cached_map.get(d["id"]) or not (cached_map[d["id"]] or {}).get("nodes")
        ]
        to_process.sort(key=lambda d: (-(1 if (d.get("page_count") or 0) >= 3 else 0), -(d.get("page_count") or 0)))

        batch = to_process[:max_docs] if max_docs > 0 else []
        batch_total = len(batch)
        if progress_cb is not None:
            progress_cb(
                {
                    "processed": 0,
                    "total": batch_total,
                    "pct": 0 if batch_total else 100,
                    "current_doc": batch[0]["filename"] if batch else "",
                }
            )

        for b_idx, d in enumerate(batch, 1):
            if progress_cb is not None:
                progress_cb(
                    {
                        "processed": b_idx - 1,
                        "total": batch_total,
                        "pct": round(((b_idx - 1) / max(1, batch_total)) * 100),
                        "current_doc": d["filename"],
                    }
                )
            try:
                dkg = self.extract_document_kg(
                    d["id"],
                    ontology=ont,
                    owner_id=owner_id,
                    force=(mode == "rebuild"),
                    evolve_ontology=evolve_ontology,
                )
                cached_map[d["id"]] = dkg
                extracted_now += 1
                ont = self.get_or_build_ontology(owner_id, force_llm_expand=False)
            except Exception as exc:
                logger.warning("Global KG doc extraction failed (%s): %s", d["id"], exc)
            if progress_cb is not None:
                progress_cb(
                    {
                        "processed": b_idx,
                        "total": batch_total,
                        "pct": round((b_idx / max(1, batch_total)) * 100),
                        "current_doc": d["filename"],
                    }
                )

        # Assemble global graph cleanly from ALL synced document subgraphs so every doc is represented
        synced_cnt = 0
        for d in completed_docs:
            dkg = cached_map.get(d["id"])
            if not dkg or not dkg.get("nodes"):
                continue
            synced_cnt += 1
            self._merge_doc_kg_into_global(nodes_by_key, edges_by_key, dkg, ont)
            doc_entries.append(
                {
                    "id": d["id"],
                    "filename": d["filename"],
                    "primary_language": d.get("primary_language") or "",
                    "triple_count": len(dkg.get("edges") or []),
                    "entity_count": len(dkg.get("nodes") or []),
                }
            )

        node_degree: dict[str, int] = {}
        for ed in edges_by_key.values():
            node_degree[ed["source"]] = node_degree.get(ed["source"], 0) + 1
            node_degree[ed["target"]] = node_degree.get(ed["target"], 0) + 1

        all_nodes = sorted(
            nodes_by_key.values(),
            key=lambda n: (
                -(int(n.get("doc_count") or 1) * 3 + node_degree.get(n["id"], 0) * 2),
                -(int(n.get("weight") or 1)),
            ),
        )
        kept_nodes = all_nodes[:120]
        kept_ids = {n["id"] for n in kept_nodes}
        kept_edges = [
            e for e in sorted(edges_by_key.values(), key=lambda x: (-(int(x.get("doc_count") or 1)), -(int(x.get("weight") or 1))))
            if e["source"] in kept_ids and e["target"] in kept_ids
        ][:260]

        kept_edges = self._connect_global_graph(kept_nodes, kept_edges, doc_meta_by_id)

        pending_cnt = max(0, len(completed_docs) - synced_cnt)
        top_names = "、".join(n["label"] for n in kept_nodes[:6])
        summary = (
            f"已基于领域本体（v{ont.get('version', 1)}）融合 {synced_cnt}/{len(completed_docs)} 篇文献的知识三元组"
            + (f"（本次增量挖掘 {extracted_now} 篇）" if extracted_now else "")
            + f"，形成 {len(kept_nodes)} 个核心实体与 {len(kept_edges)} 条跨文献语义关系"
            + (f"（核心枢纽：{top_names}）" if top_names else "")
            + (f"；尚有 {pending_cnt} 篇可继续增量挖掘。" if pending_cnt else "。")
        )

        global_graph = {
            "title": "个人图书馆全局本体知识图谱",
            "summary": summary,
            "ontology_version": ont.get("version", 1),
            "connected": True,
            "single_edge_pairs": True,
            "total_docs": len(completed_docs),
            "synced_docs": synced_cnt,
            "pending_docs": pending_cnt,
            "nodes": kept_nodes,
            "edges": kept_edges,
            "documents": doc_entries,
        }
        return db.save_library_knowledge_graph(owner_id, global_graph)

    def get_library_kg(self, owner_id: str) -> dict[str, Any]:
        cached = db.get_library_knowledge_graph(owner_id)
        if cached and cached.get("nodes") is not None:
            if not cached.get("connected") or not cached.get("single_edge_pairs"):
                return self.sync_library_kg(owner_id, mode="incremental", evolve_ontology=False, max_docs=0)
            docs = db.list_documents(owner_id=owner_id)
            completed_docs = [d for d in docs if d.get("status") == "completed"]
            synced_ids = {d["id"] for d in (cached.get("documents") or [])}
            cached["total_docs"] = len(completed_docs)
            cached["synced_docs"] = len([d for d in completed_docs if d["id"] in synced_ids])
            cached["pending_docs"] = max(0, len(completed_docs) - cached["synced_docs"])
            return cached
        # Initialize lightly with first batch so opening Global KG works seamlessly out of the box
        return self.sync_library_kg(owner_id, mode="incremental", evolve_ontology=True, max_docs=12)

    def sync_single_doc_hook(self, doc_id: str) -> None:
        """Non-blocking incremental hook run after OCR/translation completes for a document."""
        try:
            doc = db.get_document(doc_id)
            if not doc or doc.get("status") != "completed":
                return
            owner_id = doc.get("owner_id") or ""
            if not owner_id:
                return
            ont = self.get_or_build_ontology(owner_id, force_llm_expand=False)
            self.extract_document_kg(doc_id, ontology=ont, owner_id=owner_id, force=True, evolve_ontology=True)
            # Fast cache-only global assembly without triggering extra LLM work on other docs
            self.sync_library_kg(owner_id, mode="incremental", evolve_ontology=False, max_docs=0)
        except Exception as exc:
            logger.debug("Background incremental KG sync skipped (%s): %s", doc_id, exc)

    def query_graph_rag_subgraph(
        self,
        owner_id: str,
        question: str,
        query_terms: list[str],
        allowed_doc_ids: list[str] | None = None,
        max_hops: int = 2,
    ) -> dict[str, Any]:
        """Perform 1-to-2-hop GraphRAG subgraph retrieval across user's ontology-driven KG."""
        kg = db.get_library_knowledge_graph(owner_id)
        ont = self.get_or_build_ontology(owner_id, force_llm_expand=False)
        if not kg or not kg.get("nodes"):
            # Lightweight bootstrap if user asks RAG before opening Global KG panel
            kg = self.sync_library_kg(owner_id, mode="incremental", evolve_ontology=False, max_docs=8)

        all_nodes: list[dict[str, Any]] = list(kg.get("nodes") or [])
        all_edges: list[dict[str, Any]] = list(kg.get("edges") or [])
        if not all_nodes:
            return {
                "hit": False,
                "nodes": [],
                "edges": [],
                "triple_lines": [],
                "expansion_terms": [],
                "boost_blocks": {},
                "subgraph": None,
            }

        allowed_set = set(allowed_doc_ids) if allowed_doc_ids else None
        node_map: dict[str, dict[str, Any]] = {}
        for nd in all_nodes:
            if allowed_set is not None:
                nd_docs = set(nd.get("document_ids") or [])
                if not (nd_docs & allowed_set):
                    continue
            node_map[nd["id"]] = nd

        valid_edges: list[dict[str, Any]] = []
        adj: dict[str, list[dict[str, Any]]] = {}
        for ed in all_edges:
            if ed["source"] not in node_map or ed["target"] not in node_map:
                continue
            if allowed_set is not None:
                ed_docs = set(ed.get("document_ids") or [])
                if ed_docs and not (ed_docs & allowed_set):
                    continue
            valid_edges.append(ed)
            adj.setdefault(ed["source"], []).append(ed)
            adj.setdefault(ed["target"], []).append(ed)

        q_low = (question or "").lower()
        clean_terms = [t.strip().lower() for t in query_terms if t and len(t.strip()) >= 2]
        seed_scores: dict[str, float] = {}
        for nid, nd in node_map.items():
            sc = 0.0
            lbl = (nd.get("label") or "").lower()
            aliases = [str(a).lower() for a in (nd.get("aliases") or [])]
            desc = (nd.get("desc") or "").lower()
            if lbl and lbl in q_low:
                sc += 6.0
            for al in aliases:
                if al and al in q_low:
                    sc += 4.5
            for t in clean_terms:
                if t == lbl:
                    sc += 5.0
                elif t in lbl or (lbl and lbl in t):
                    sc += 3.0
                elif any(t in al for al in aliases):
                    sc += 2.2
                elif t in desc:
                    sc += 1.0
            if sc > 0:
                seed_scores[nid] = sc + min(2.0, int(nd.get("doc_count") or 1) * 0.25)

        if not seed_scores and clean_terms:
            # Edge relation fallback match
            for ed in valid_edges:
                rl = (ed.get("relation") or "").lower()
                if any(t in rl for t in clean_terms):
                    seed_scores[ed["source"]] = seed_scores.get(ed["source"], 0.0) + 1.5
                    seed_scores[ed["target"]] = seed_scores.get(ed["target"], 0.0) + 1.5

        if not seed_scores:
            return {
                "hit": False,
                "nodes": [],
                "edges": [],
                "triple_lines": [],
                "expansion_terms": [],
                "boost_blocks": {},
                "subgraph": None,
            }

        ranked_seeds = [nid for nid, _ in sorted(seed_scores.items(), key=lambda x: -x[1])[:6]]
        visited_nodes: dict[str, int] = {nid: 0 for nid in ranked_seeds}
        frontier = list(ranked_seeds)
        selected_edges: list[dict[str, Any]] = []
        seen_edge_ids: set[tuple[str, str, str]] = set()

        for hop in range(1, max_hops + 1):
            next_frontier: list[str] = []
            for cur_id in frontier:
                cur_edges = sorted(
                    adj.get(cur_id, []),
                    key=lambda e: (-(int(e.get("doc_count") or 1)), -(int(e.get("weight") or 1))),
                )[:8]
                for ed in cur_edges:
                    ek = (ed["source"], ed["target"], ed["relation"])
                    if ek not in seen_edge_ids and len(selected_edges) < 28:
                        seen_edge_ids.add(ek)
                        selected_edges.append(ed)
                    nbr = ed["target"] if ed["source"] == cur_id else ed["source"]
                    if nbr not in visited_nodes and len(visited_nodes) < 22:
                        visited_nodes[nbr] = hop
                        next_frontier.append(nbr)
            frontier = next_frontier
            if not frontier:
                break

        sub_nodes = [node_map[nid] for nid in visited_nodes if nid in node_map]
        sub_ids = {n["id"] for n in sub_nodes}
        sub_edges = [e for e in selected_edges if e["source"] in sub_ids and e["target"] in sub_ids]

        triple_lines: list[str] = []
        boost_blocks: dict[str, float] = {}
        expansion_terms: list[str] = []

        for nd in sub_nodes:
            if nd["label"] not in expansion_terms and nd["label"].lower() not in q_low:
                expansion_terms.append(nd["label"])
            for ev in nd.get("evidences") or []:
                bid = ev.get("block_id")
                if bid:
                    boost_blocks[bid] = max(boost_blocks.get(bid, 0.0), 4.5 if visited_nodes.get(nd["id"], 9) == 0 else 2.5)

        for ed in sub_edges[:18]:
            sn = node_map.get(ed["source"], {}).get("label") or ed["source"]
            tn = node_map.get(ed["target"], {}).get("label") or ed["target"]
            evs = ed.get("evidences") or []
            cite_tag = f"（见《{evs[0]['filename']}》p.{evs[0]['page_number']}）" if evs else ""
            triple_lines.append(f"- ({sn}) —[{ed['relation']}]→ ({tn}){cite_tag}" + (f"：{ed['desc'][:80]}" if ed.get("desc") else ""))
            for ev in evs:
                bid = ev.get("block_id")
                if bid:
                    boost_blocks[bid] = max(boost_blocks.get(bid, 0.0), 5.0)

        subgraph = {
            "title": f"GraphRAG 本体子图检索（命中 {len(sub_nodes)} 实体 · {len(sub_edges)} 关系）",
            "summary": (
                f"基于领域本体 v{ont.get('version', 1)} 从个人知识图谱出发，完成 {max_hops} 跳多跳遍历，"
                f"命中种子实体「{'、'.join(node_map[s]['label'] for s in ranked_seeds[:4])}」及其跨文献关联路径。"
            ),
            "nodes": sub_nodes,
            "edges": sub_edges,
        }
        return {
            "hit": True,
            "ontology_version": ont.get("version", 1),
            "seed_labels": [node_map[s]["label"] for s in ranked_seeds if s in node_map],
            "nodes": sub_nodes,
            "edges": sub_edges,
            "triple_lines": triple_lines,
            "expansion_terms": expansion_terms[:12],
            "boost_blocks": boost_blocks,
            "subgraph": subgraph,
        }


kg_service = KnowledgeGraphService()
