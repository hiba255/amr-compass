"""
graph.py — Architecture MULTI-AGENT de l'Agentic RAG, construite avec LangGraph.

    Utilisateur
        │
    [garde-fou entrée] ──(refus)──────────────────────────────┐
        │                                                       │
    [ORCHESTRATEUR]  choisit les agents + réécrit la question  │
        │   (hors périmètre) ───────────────────────────────────┤
        ├──> [Agent Documents]  retriever FAISS (+ reformulation)
        ├──> [Agent SQL]        texte -> SQL lecture seule (+ correction d'erreur)
        └──> [Agent Web]        DuckDuckGo (+ reformulation)
        │
    [SYNTHÈSE]  réponse citée [D1] [S1] [W1]
        │
    [VÉRIFICATEUR]  Reflection : contrôle et corrige
        │
    [garde-fou sortie] ─> réponse + sources + trace  <──────────┘

État partagé (AgentState) : question, historique (mémoire), agents choisis, résultats de chaque agent,
trace de chaque action, compteurs (appels LLM, tokens). La mémoire conversationnelle est gardée par
le checkpointer LangGraph (MemorySaver), une conversation = un thread_id.

Utilisation :
    python -m src.agentic.graph "Compare la résistance de Klebsiella en 2014 et 2019"
"""

import argparse
import re
import textwrap
import time
import uuid
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from src.agentic import prompts as P
from src.agentic.guardrails import check_input, check_output, clean_citations
from src.agentic.llm import call_llm, model_name, parse_json
from src.agentic.tools import doc_search, web_search
from src.config import INSUFFICIENT_MSG, MAX_HISTORY_TURNS, MAX_REFLECTIONS, MAX_RETRIES
from src.database import get_schema, rows_to_text, run_readonly_query
from src.retriever import format_source

AGENT_NAMES = ("docs", "sql", "web")


class AgentState(TypedDict, total=False):
    question: str
    history: list[dict]          # mémoire : [{"q": ..., "a": ...}] (persistée par le checkpointer)
    standalone: str              # question réécrite (autonome)
    out_of_scope: bool
    blocked: str                 # motif de refus du garde-fou d'entrée
    agents: list[str]            # agents choisis par l'orchestrateur
    pending: list[str]           # agents restant à exécuter
    tasks: dict[str, str]        # tâche donnée à chaque agent
    allowed: list[str]           # sources autorisées (étude comparative : ["docs"] = documents uniquement)
    docs: list[dict]
    sql: dict
    web: list[dict]
    answer: str
    verification: dict
    sources: list[dict]
    trace: list[dict]
    llm_calls: int
    tokens_in: int
    tokens_out: int
    t0: float


# --------------------------------------------------------------------------- utilitaires
def _log(state: AgentState, agent: str, action: str, detail: str = "", **extra) -> list[dict]:
    """Ajoute une étape à la trace (traçabilité des actions et observations)."""
    entry = {"step": len(state.get("trace", [])) + 1, "agent": agent, "action": action,
             "detail": detail, "t": round(time.time() - state.get("t0", time.time()), 1)}
    entry.update(extra)
    return state.get("trace", []) + [entry]


def _llm(state: AgentState, system: str, user: str, json_mode: bool) -> tuple[str, dict, dict]:
    """Appel LLM + mise à jour des compteurs. Renvoie (texte, mesures, mises_à_jour_compteurs)."""
    text, m = call_llm(system, user, json_mode)
    counters = {"llm_calls": state.get("llm_calls", 0) + 1,
                "tokens_in": state.get("tokens_in", 0) + m["tokens_in"],
                "tokens_out": state.get("tokens_out", 0) + m["tokens_out"]}
    return text, m, counters


def _history_text(state: AgentState) -> str:
    hist = state.get("history", [])[-MAX_HISTORY_TURNS:]
    if not hist:
        return "(aucun)"
    return "\n".join(f"Utilisateur : {h['q']}\nAssistant : {h['a'][:400]}" for h in hist)


def _heuristic_route(question: str) -> list[str]:
    """Plan B si l'orchestrateur ne renvoie pas un JSON valide : routage par mots-clés."""
    q = question.lower()
    agents = ["docs"]
    if any(w in q for w in ("taux", "%", "combien", "liste", "évolution", "evolution", "compar", "moyenne",
                            "rate", "how many", "list", "reserve", "watch", "access", "aware")):
        agents.append("sql")
    if any(w in q for w in ("actualité", "récent", "recent", "2025", "2026", "aujourd", "latest", "news", "web")):
        agents.append("web")
    return agents


JOINS = ("FROM resistances JOIN bacteries ON bacteries.id = resistances.bacterie_id "
         "JOIN antibiotiques ON antibiotiques.id = resistances.antibiotique_id")


def _repair_sql(sql: str) -> tuple[str, str]:
    """Corrige les erreurs fréquentes des petits LLM avant d'exécuter la requête.
    Renvoie (requête, description de la correction ou "")."""
    fixes = []
    uses_other = re.search(r"\b(bacteries|antibiotiques)\.", sql, re.IGNORECASE)
    if uses_other and not re.search(r"\bjoin\b", sql, re.IGNORECASE) and \
            re.search(r"\bfrom\s+resistances\b(?!\s+\w+\s+join)", sql, re.IGNORECASE):
        sql = re.sub(r"\bfrom\s+resistances\b", JOINS, sql, count=1, flags=re.IGNORECASE)
        fixes.append("jointures ajoutées")
    new = re.sub(r"(\w+\.)?source\s*=\s*'[^']*'", "1=1", sql, flags=re.IGNORECASE)
    if new != sql:
        sql, _ = new, fixes.append("filtre inutile sur la source retiré")
    return sql, ", ".join(fixes)


def _rewrite(state: AgentState, source: str, query: str):
    text, m, counters = _llm(state, P.REWRITE_SYSTEM, P.REWRITE_USER.format(source=source, query=query), True)
    new_q = str(parse_json(text).get("requete", "")).strip() or query
    return new_q, m, counters


# --------------------------------------------------------------------------- nœuds
def guard_in(state: AgentState) -> dict:
    ok, reason = check_input(state["question"])
    if ok:
        return {"trace": _log(state, "Garde-fou", "entrée validée")}
    return {"blocked": reason, "trace": _log(state, "Garde-fou", "entrée refusée", reason)}


def orchestrator(state: AgentState) -> dict:
    user = P.ORCHESTRATOR_USER.format(history=_history_text(state), question=state["question"])
    text, m, counters = _llm(state, P.ORCHESTRATOR_SYSTEM, user, True)
    plan = parse_json(text)
    standalone = str(plan.get("question_autonome") or state["question"]).strip()
    out = bool(plan.get("hors_perimetre", False))
    agents = [a for a in plan.get("agents", []) if a in AGENT_NAMES] if isinstance(plan.get("agents"), list) else []
    agents = list(dict.fromkeys(agents))                     # sans doublon, ordre gardé
    tasks = plan.get("taches") if isinstance(plan.get("taches"), dict) else {}
    note = ""
    if not plan:                                             # JSON illisible -> plan B
        agents, note = _heuristic_route(state["question"]), " (plan B : routage par mots-clés)"
    elif not agents and not out:
        agents = ["docs"]
    allowed = state.get("allowed") or list(AGENT_NAMES)
    if not out:
        agents = [a for a in agents if a in allowed] or [allowed[0]]
    tasks = {a: str(tasks.get(a) or standalone) for a in agents}
    detail = ("hors périmètre" if out else f"agents : {', '.join(agents)}") + note
    if standalone != state["question"]:
        detail += f" | question réécrite : « {standalone} »"
    return {"standalone": standalone, "out_of_scope": out, "agents": agents, "pending": list(agents),
            "tasks": tasks, **counters,
            "trace": _log(state, "Orchestrateur", "plan", detail, seconds=m["seconds"],
                          tokens=m["tokens_in"] + m["tokens_out"])}


def doc_agent(state: AgentState) -> dict:
    query, updates = state["tasks"].get("docs", state["standalone"]), {}
    trace = state.get("trace", [])
    try:
        res = doc_search(query)
        trace = _log({**state, "trace": trace}, "Agent Documents", "recherche",
                     f"« {query} » -> meilleur score {res['best_score']}")
        tries = 0
        while not res["enough"] and tries < MAX_RETRIES:     # résultat insuffisant -> reformulation
            tries += 1
            st = {**state, **updates}
            query, m, counters = _rewrite(st, "documents PDF", query)
            updates.update(counters)
            res = doc_search(query)
            trace = _log({**state, "trace": trace}, "Agent Documents", "reformulation",
                         f"« {query} » -> meilleur score {res['best_score']}", seconds=m["seconds"])
        docs = res["chunks"] if res["enough"] else []
        if not docs:
            trace = _log({**state, "trace": trace}, "Agent Documents", "aucun passage pertinent",
                         "score sous le seuil")
    except Exception as e:                                   # gestion d'erreur : l'agent ne bloque pas le graphe
        docs = []
        trace = _log({**state, "trace": trace}, "Agent Documents", "erreur", str(e)[:200])
    return {"docs": docs, "pending": [a for a in state["pending"] if a != "docs"], "trace": trace, **updates}


def sql_agent(state: AgentState) -> dict:
    task, updates = state["tasks"].get("sql", state["standalone"]), {}
    trace, result, feedback = state.get("trace", []), {}, ""
    system = P.SQL_SYSTEM.format(schema=get_schema())
    tried = set()
    for attempt in range(MAX_RETRIES + 2):                   # 1 essai + corrections
        st = {**state, **updates}
        text, m, counters = _llm(st, system, P.SQL_USER.format(task=task, feedback=feedback), True)
        updates.update(counters)
        sql = str(parse_json(text).get("sql", "")).strip()
        sql, fix = _repair_sql(sql)
        if sql in tried:                                     # le LLM répète la même requête : inutile d'insister
            trace = _log({**state, "trace": trace}, "Agent SQL", "arrêt", "même requête proposée deux fois")
            break
        tried.add(sql)
        if fix:
            trace = _log({**state, "trace": trace}, "Agent SQL", "requête réparée", fix)
        try:
            result = run_readonly_query(sql)
            trace = _log({**state, "trace": trace}, "Agent SQL", "requête exécutée",
                         f"{result['n_rows']} ligne(s)", sql=result["sql"], seconds=m["seconds"])
            if result["n_rows"] > 0:
                break
            feedback = ("La requête précédente n'a renvoyé AUCUNE ligne :\n" + sql +
                        "\nÉlargis les filtres (LIKE '%...%', sans accents, moins de conditions).")
        except Exception as e:                               # SQL invalide ou refusé -> on renvoie l'erreur au LLM
            trace = _log({**state, "trace": trace}, "Agent SQL", "erreur SQL", str(e)[:200], sql=sql)
            feedback = f"La requête précédente a échoué :\n{sql}\nErreur : {e}\nCorrige-la."
            result = {}
    return {"sql": result if result.get("n_rows") else {},
            "pending": [a for a in state["pending"] if a != "sql"], "trace": trace, **updates}


def web_agent(state: AgentState) -> dict:
    query, updates = state["tasks"].get("web", state["standalone"]), {}
    trace, results = state.get("trace", []), []
    for attempt in range(MAX_RETRIES + 1):
        try:
            results = web_search(query)
            trace = _log({**state, "trace": trace}, "Agent Web", "recherche",
                         f"« {query} » -> {len(results)} résultat(s)")
        except Exception as e:
            trace = _log({**state, "trace": trace}, "Agent Web", "erreur", str(e)[:200])
            results = []
        if results or attempt == MAX_RETRIES:
            break
        query, m, counters = _rewrite({**state, **updates}, "moteur de recherche Web", query)
        updates.update(counters)
        trace = _log({**state, "trace": trace}, "Agent Web", "reformulation", f"« {query} »", seconds=m["seconds"])
    return {"web": results, "pending": [a for a in state["pending"] if a != "web"], "trace": trace, **updates}


def _build_sources(state: AgentState) -> tuple[str, list[dict]]:
    """Étiquette les résultats : [D1..] documents, [S1] SQL, [W1..] Web. Renvoie (texte prompt, liste)."""
    blocks, sources = [], []
    for i, c in enumerate(state.get("docs", []), 1):
        blocks.append(f"[D{i}] (Document : {format_source(c)})\n{c['content']}")
        sources.append({"label": f"D{i}", "type": "doc", "title": c["title"], "year": c["year"],
                        "page": c["page"], "doc_id": c["doc_id"], "score": round(c["score"], 3),
                        "content": c["content"]})
    sql = state.get("sql") or {}
    if sql.get("rows"):
        table = rows_to_text(sql)
        blocks.append(f"[S1] (Base SQL AMR Compass, requête : {sql['sql']})\n{table}")
        sources.append({"label": "S1", "type": "sql", "title": "Base SQL AMR Compass", "sql": sql["sql"],
                        "columns": sql["columns"], "rows": sql["rows"]})
    for i, r in enumerate(state.get("web", []), 1):
        blocks.append(f"[W{i}] (Web : {r['title']} — {r['url']})\n{r['snippet']}")
        sources.append({"label": f"W{i}", "type": "web", "title": r["title"], "url": r["url"],
                        "content": r["snippet"]})
    return "\n\n".join(blocks), sources


def synthesizer(state: AgentState) -> dict:
    text_sources, sources = _build_sources(state)
    if not sources:                                          # recherche infructueuse : pas d'appel LLM inutile
        return {"answer": INSUFFICIENT_MSG, "sources": [],
                "trace": _log(state, "Synthèse", "aucune source", "réponse « information insuffisante »")}
    user = P.SYNTH_USER.format(history=_history_text(state), sources=text_sources, question=state["standalone"])
    answer, m, counters = _llm(state, P.SYNTH_SYSTEM, user, False)
    return {"answer": answer, "sources": sources, **counters,
            "trace": _log(state, "Synthèse", "réponse rédigée", f"{len(sources)} source(s) disponibles",
                          seconds=m["seconds"], tokens=m["tokens_in"] + m["tokens_out"])}


def verifier(state: AgentState) -> dict:
    """Reflection : le Vérificateur relit la réponse face aux sources et la corrige si besoin."""
    if not state.get("sources") or state["answer"].startswith("Information insuffisante"):
        return {"verification": {"correct": True, "problemes": "", "skipped": True}}
    text_sources, _ = _build_sources(state)
    answer, reflections = state["answer"], 0
    verification = {"correct": True, "problemes": ""}
    updates, trace = {}, state.get("trace", [])
    while reflections < MAX_REFLECTIONS:
        st = {**state, **updates}
        text, m, counters = _llm(st, P.VERIFY_SYSTEM, P.VERIFY_USER.format(
            sources=text_sources, question=state["standalone"], answer=answer), True)
        updates.update(counters)
        v = parse_json(text)
        correct = v.get("correct", True) in (True, "true", "True")
        fixed = str(v.get("reponse_corrigee", "")).strip()
        verification = {"correct": correct, "problemes": str(v.get("problemes", ""))[:400]}
        reflections += 1
        if correct or not fixed:
            trace = _log({**state, "trace": trace}, "Vérificateur",
                         "réponse validée" if correct else "problème signalé (non corrigé)",
                         verification["problemes"], seconds=m["seconds"])
            break
        answer = fixed
        trace = _log({**state, "trace": trace}, "Vérificateur", "réponse corrigée", verification["problemes"],
                     seconds=m["seconds"])
    verification["reflections"] = reflections
    return {"answer": answer, "verification": verification, "trace": trace, **updates}


def finalize(state: AgentState) -> dict:
    """Garde-fou de sortie + mise à jour de la mémoire conversationnelle."""
    if state.get("blocked"):
        answer, sources = state["blocked"], []
    elif state.get("out_of_scope"):
        answer, sources = ("Cette question est hors du périmètre d'AMR Compass, qui répond uniquement sur la "
                           "résistance aux antibiotiques et leur usage (Tunisie, OMS)."), []
    else:
        sources = state.get("sources", [])
        answer, cited = clean_citations(state.get("answer", ""), {s["label"] for s in sources})
        answer = check_output(answer)
        for s in sources:
            s["cited"] = s["label"] in cited
    history = (state.get("history") or []) + [{"q": state["question"], "a": answer}]
    return {"answer": answer, "sources": sources, "history": history[-10:],
            "trace": _log(state, "Garde-fou", "sortie contrôlée")}


# --------------------------------------------------------------------------- routage
def after_guard(state: AgentState) -> str:
    return "finalize" if state.get("blocked") else "orchestrator"


def next_agent(state: AgentState) -> str:
    """Délégation : envoie au prochain agent choisi, puis à la synthèse."""
    if state.get("out_of_scope"):
        return "finalize"
    pending = state.get("pending", [])
    if pending:
        return f"{pending[0]}_agent"
    nothing = not state.get("docs") and not (state.get("sql") or {}).get("rows") and not state.get("web")
    allowed = state.get("allowed") or list(AGENT_NAMES)
    if nothing and "docs" not in state.get("agents", []) and "docs" in allowed:
        return "fallback"                                    # repli : personne n'a rien trouvé -> documents
    return "synthesizer"


def fallback(state: AgentState) -> dict:
    """Adaptation : les agents choisis n'ont rien trouvé, l'orchestrateur délègue aux documents."""
    return {"agents": state.get("agents", []) + ["docs"], "pending": ["docs"],
            "tasks": {**state.get("tasks", {}), "docs": state["standalone"]},
            "trace": _log(state, "Orchestrateur", "repli", "aucun résultat : délégation à l'Agent Documents")}


def build_graph(checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("guard_in", guard_in)
    g.add_node("orchestrator", orchestrator)
    g.add_node("docs_agent", doc_agent)
    g.add_node("sql_agent", sql_agent)
    g.add_node("web_agent", web_agent)
    g.add_node("fallback", fallback)
    g.add_node("synthesizer", synthesizer)
    g.add_node("verifier", verifier)
    g.add_node("finalize", finalize)

    g.add_edge(START, "guard_in")
    g.add_conditional_edges("guard_in", after_guard, ["orchestrator", "finalize"])
    routes = ["docs_agent", "sql_agent", "web_agent", "fallback", "synthesizer", "finalize"]
    g.add_edge("fallback", "docs_agent")
    for node in ("orchestrator", "docs_agent", "sql_agent", "web_agent"):
        g.add_conditional_edges(node, next_agent, routes)
    g.add_edge("synthesizer", "verifier")
    g.add_edge("verifier", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)


_MEMORY = MemorySaver()
GRAPH = build_graph(_MEMORY)


def run_agent(question: str, thread_id: str | None = None, allowed: list[str] | None = None) -> dict[str, Any]:
    """Lance l'Agentic RAG. Même thread_id = même conversation (mémoire).
    allowed : limite les sources (ex. ["docs"] pour comparer au RAG classique à sources identiques)."""
    thread_id = thread_id or str(uuid.uuid4())
    t0 = time.time()
    # Les champs « par question » sont remis à zéro ; l'historique est gardé par le checkpointer.
    init = {"question": question.strip(), "t0": t0, "blocked": "", "out_of_scope": False, "standalone": question,
            "agents": [], "pending": [], "tasks": {}, "docs": [], "sql": {}, "web": [], "answer": "",
            "verification": {}, "sources": [], "trace": [], "llm_calls": 0, "tokens_in": 0, "tokens_out": 0,
            "allowed": list(allowed or AGENT_NAMES)}
    final = GRAPH.invoke(init, config={"configurable": {"thread_id": thread_id}, "recursion_limit": 20})
    return {
        "question": question, "standalone": final.get("standalone", question), "answer": final["answer"],
        "sources": final.get("sources", []), "agents": final.get("agents", []), "trace": final.get("trace", []),
        "verification": final.get("verification", {}), "llm_calls": final.get("llm_calls", 0),
        "tokens_in": final.get("tokens_in", 0), "tokens_out": final.get("tokens_out", 0),
        "seconds": round(time.time() - t0, 1), "model": model_name(), "thread_id": thread_id,
        "insufficient": final["answer"].startswith("Information insuffisante"),
        "blocked": bool(final.get("blocked")), "out_of_scope": bool(final.get("out_of_scope")),
    }


def print_run(r: dict) -> None:
    print(f"Question : {r['question']}")
    if r["standalone"] != r["question"]:
        print(f"Réécrite : {r['standalone']}")
    print(f"Agents   : {', '.join(r['agents']) or '-'} | modèle : {r['model']} | {r['seconds']} s | "
          f"{r['llm_calls']} appels LLM | tokens : {r['tokens_in']} in / {r['tokens_out']} out\n")
    print("TRACE :")
    for t in r["trace"]:
        print(f"  {t['step']:>2}. [{t['t']:>5}s] {t['agent']:<16} {t['action']:<24} {t['detail']}")
        if t.get("sql"):
            print(f"      SQL : {t['sql']}")
    print("\nRÉPONSE :")
    print(textwrap.fill(r["answer"], width=100))
    print("\nSOURCES CITÉES :")
    for s in r["sources"]:
        if not s.get("cited"):
            continue
        if s["type"] == "doc":
            print(f"  [{s['label']}] {s['title']} ({s['year']}), p. {s['page']}")
        elif s["type"] == "sql":
            print(f"  [{s['label']}] Base SQL : {s['sql']}")
        else:
            print(f"  [{s['label']}] {s['title']} — {s['url']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Agentic RAG multi-sources AMR Compass")
    ap.add_argument("questions", nargs="+", help="une ou plusieurs questions (même conversation)")
    args = ap.parse_args()
    tid = str(uuid.uuid4())
    for q in args.questions:
        print_run(run_agent(q, tid))
        print("\n" + "=" * 100 + "\n")