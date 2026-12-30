# backend/evaluate_rag.py
import os
import sys
import json
import uuid
import warnings

# ── 0. Imports et configurations initiales ──────────────────────────────────
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

warnings.filterwarnings("ignore", category=DeprecationWarning)

from dotenv import load_dotenv
load_dotenv()

from datasets import Dataset
from ragas_dataset import test_dataset
from ragas import evaluate
from ragas.run_config import RunConfig

# ── 1. Import métriques LEGACY ───────────────────────────────────────────────
from ragas.metrics._faithfulness import Faithfulness
from ragas.metrics._answer_relevance import AnswerRelevancy
from ragas.metrics._context_precision import ContextPrecision
from ragas.metrics._context_recall import ContextRecall

# ── 2. Configure le LLM juge (Groq par défaut, ou Ollama en fallback) ────────
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama, OllamaEmbeddings
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import LangchainEmbeddingsWrapper

class PatchedChatGroq(ChatGroq):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        kwargs.pop('n', None)
        message_dicts, params = self._create_message_dicts(messages, stop)
        params = {**params, **kwargs}
        params.pop('n', None)
        response = self.client.create(messages=message_dicts, **params)
        return self._create_chat_result(response, params)

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        kwargs.pop('n', None)
        message_dicts, params = self._create_message_dicts(messages, stop)
        params = {**params, **kwargs}
        params.pop('n', None)
        response = await self.async_client.create(messages=message_dicts, **params)
        return self._create_chat_result(response, params)

GROQ_KEY    = os.getenv("GROQ_API_KEY")
OLLAMA_URL  = os.getenv("OLLAMA_URL",   "http://localhost:11434")
JUDGE_MODEL = os.getenv("JUDGE_MODEL")

if GROQ_KEY and not JUDGE_MODEL:
    # Par défaut : llama-3.1-8b-instant (limite 500k TPD, idéal pour éviter les 429)
    JUDGE_NAME = "Groq (llama-3.1-8b-instant)"
    lc_llm = PatchedChatGroq(
        model="llama-3.1-8b-instant",
        api_key=GROQ_KEY,
        temperature=0,
    )
elif JUDGE_MODEL and "groq" in JUDGE_MODEL.lower():
    model_name = JUDGE_MODEL.split("/")[-1]
    JUDGE_NAME = f"Groq ({model_name})"
    lc_llm = PatchedChatGroq(
        model=model_name,
        api_key=GROQ_KEY,
        temperature=0,
    )
else:
    model_name = JUDGE_MODEL if JUDGE_MODEL else "llama3.2:3b"
    JUDGE_NAME = f"Ollama ({model_name})"
    lc_llm = ChatOllama(
        model=model_name,
        base_url=OLLAMA_URL,
        temperature=0,
    )

judge_llm = LangchainLLMWrapper(lc_llm)

lc_embeddings = OllamaEmbeddings(
    model=os.getenv("EMBED_MODEL", "bge-m3"),
    base_url=OLLAMA_URL,
)
judge_embeddings = LangchainEmbeddingsWrapper(lc_embeddings)

# ── 3. Instanciation des métriques ───────────────────────────────────────────
run_cfg           = RunConfig(max_workers=1, timeout=120, max_retries=3)
faithfulness      = Faithfulness(llm=judge_llm)
answer_relevancy  = AnswerRelevancy(llm=judge_llm, embeddings=judge_embeddings)
context_precision = ContextPrecision(llm=judge_llm)
context_recall    = ContextRecall(llm=judge_llm)

from rag import ask, vector_store as vs

# ── 4. Charge le dataset de test ─────────────────────────────────────────────
if isinstance(test_dataset, list):
    test_dataset = Dataset.from_dict({
        "question":     [item["question"]     for item in test_dataset],
        "ground_truth": [item["ground_truth"] for item in test_dataset],
    })

print("[+] Initialisation RAGAS...")

import time

def ask_with_retry(question, thread_id, max_retries=3, backoff=5):
    for attempt in range(max_retries):
        try:
            return ask(question, thread_id=thread_id)
        except Exception as e:
            if attempt < max_retries - 1:
                wait = backoff * (2 ** attempt)
                print(f"[!] ask() failed (attempt {attempt+1}/{max_retries}): {e}. Retry in {wait}s...")
                time.sleep(wait)
            else:
                print(f"[!] ask() failed after {max_retries} attempts: {e}")
                raise


# ── 2. Génère les réponses + contextes pour chaque question ──────────────────
print("[+] Generation des reponses RAG...")

questions     = []
answers       = []
contexts      = []
ground_truths = []

for i, item in enumerate(test_dataset):
    print(f"  Question {i+1}/{len(test_dataset)}: {item['question'][:60]}...")

    # AMELIORATION A : thread_id unique par question → pas de contamination croisée
    thread_id = f"eval_{uuid.uuid4().hex}"

    try:
        # Appelle le pipeline RAG complet
        result = ask_with_retry(item["question"], thread_id=thread_id)
        reponse = result["reponse"]

        # AMELIORATION B : utilise les VRAIES sources du RAG (pas une recherche séparée)
        # result["sources"] contient les chunks effectivement utilisés par le LLM
        if result["sources"]:
            retrieved_texts = [
                s.get("extrait", "") for s in result["sources"]
                if s.get("extrait", "").strip()
            ]
        else:
            # Fallback : chercher directement dans Qdrant avec k=3
            retrieved_docs = vs.similarity_search(item["question"], k=3)
            retrieved_texts = [doc.page_content for doc in retrieved_docs]

        # Toujours avoir au moins un contexte non vide
        if not retrieved_texts:
            retrieved_texts = ["Aucun contexte trouve."]

        questions.append(item["question"])
        answers.append(reponse)
        contexts.append(retrieved_texts)
        ground_truths.append(item["ground_truth"])

        print(f"    -> Reponse ({len(reponse)} chars): {reponse[:80]}...")
        print(f"    -> {len(retrieved_texts)} chunks sources utilises")

    except Exception as e:
        print(f"    [!] Erreur ask(): {e}")
        # Fallback : chercher dans Qdrant même en cas d'erreur
        try:
            retrieved_docs = vs.similarity_search(item["question"], k=3)
            retrieved_texts = [doc.page_content for doc in retrieved_docs if doc.page_content.strip()]
        except Exception:
            retrieved_texts = ["Erreur de recuperation du contexte."]

        questions.append(item["question"])
        answers.append("Erreur lors de la generation de la reponse.")
        contexts.append(retrieved_texts if retrieved_texts else ["Aucun contexte."])
        ground_truths.append(item["ground_truth"])

# ── 5. Crée le Dataset RAGAS (format legacy: contexts + ground_truth) ────────
ragas_dataset = Dataset.from_dict({
    "question":     questions,
    "answer":       answers,
    "contexts":     contexts,      # liste de listes de strings
    "ground_truth": ground_truths,
})

print(f"\n[+] Dataset cree : {len(questions)} exemples")
print(f"[+] Modele juge  : {JUDGE_NAME}")

# ── 6. Lance l'évaluation ─────────────────────────────────────────────────────
print("\n[+] Evaluation RAGAS en cours (sequentiel, max_workers=1)...")

results = evaluate(
    dataset=ragas_dataset,
    metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
    run_config=run_cfg,
    raise_exceptions=False,
)

# ── 5. Affiche et sauvegarde les résultats ───────────────────────────────────
print("\n" + "="*60)
print("RESULTATS RAGAS — SYSTEME BCT-RAG")
print("="*60)

df = results.to_pandas()

def safe_mean(metric_name):
    if metric_name in df.columns:
        val = df[metric_name].dropna().mean()
        return float(val) if val == val else 0.0  # nan check
    return 0.0

scores = {
    "faithfulness":      safe_mean("faithfulness"),
    "answer_relevancy":  safe_mean("answer_relevancy"),
    "context_precision": safe_mean("context_precision"),
    "context_recall":    safe_mean("context_recall"),
}

interpretations = {
    "faithfulness":      "Fidelite (absence d'hallucination)",
    "answer_relevancy":  "Pertinence de la reponse",
    "context_precision": "Precision du retrieval",
    "context_recall":    "Rappel du retrieval",
}

for metric, score in scores.items():
    status = "[OK]" if score >= 0.7 else "[!]" if score >= 0.5 else "[X]"
    print(f"{status} {interpretations[metric]:<35} : {score:.3f} / 1.000")

score_global = sum(scores.values()) / len(scores)
print("-"*60)
print(f"Score global                              : {score_global:.3f} / 1.000")
print("="*60)

# Sauvegarde JSON enrichie
output = {
    "model_juge":   JUDGE_NAME,
    "scores":       scores,
    "score_global": score_global,
    "details": []
}
for i, row in df.iterrows():
    output["details"].append({
        "question":          questions[i],
        "reponse":           answers[i],
        "ground_truth":      ground_truths[i],
        "nb_chunks":         len(contexts[i]),
        "faithfulness":      row.get("faithfulness", None),
        "answer_relevancy":  row.get("answer_relevancy", None),
        "context_precision": row.get("context_precision", None),
        "context_recall":    row.get("context_recall", None),
    })

with open("ragas_results.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2, default=str)

print("\n[+] Resultats sauvegardes dans ragas_results.json")

# Affiche le détail par question
print("\nDETAIL PAR QUESTION :")
print("-"*60)
for i, row in df.iterrows():
    def fmt(v):
        try:
            return f"{float(v):.3f}" if v == v else " N/A"
        except Exception:
            return " N/A"
    print(f"\nQ{i+1}: {questions[i][:70]}...")
    print(f"  Faithfulness     : {fmt(row.get('faithfulness'))}")
    print(f"  Answer Relevancy : {fmt(row.get('answer_relevancy'))}")
    print(f"  Context Precision: {fmt(row.get('context_precision'))}")
    print(f"  Context Recall   : {fmt(row.get('context_recall'))}")