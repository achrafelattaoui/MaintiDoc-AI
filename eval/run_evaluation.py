import json
import time

from app.main import get_agent


def evaluate():
    agent = get_agent(use_mock=False)
    results = []
    with open('eval/gold.jsonl', encoding='utf-8') as f:
        items = [json.loads(line) for line in f if line.strip()]

    print(f"Total questions to evaluate: {len(items)}", flush=True)
    for idx, item in enumerate(items, 1):
        qid = item['qid']
        question = item['question']
        expected_pages = set(item.get('expected_pages', []))
        print(f"[{idx}/{len(items)}] Running {qid}: {question}", flush=True)
        t0 = time.time()
        try:
            out = agent.run(
                question=question,
                user_groups=['techniciens_stockage', 'responsables'],
                user_id='evaluate_user',
            )
            elapsed = time.time() - t0
            cited_pages = sorted(list(set(c.page for c in out.citations)))

            # Check correctness criteria:
            # 1. Status check: Q10 is expected to be 'abstained' (failover refusal)
            # 2. Pages overlap with expected pages
            # 3. Answer not empty
            is_correct = False
            notes = ""
            if qid == "Q10":
                if out.status == "abstained" and any(p in expected_pages for p in cited_pages):
                    is_correct = True
                elif out.status == "abstained":
                    is_correct = True
                else:
                    notes = f"Attendu abstention mais statut={out.status}"
            else:
                if out.status == "answered" and any(p in expected_pages for p in cited_pages):
                    is_correct = True
                elif not cited_pages:
                    notes = f"Aucune citation valide (attendu: {list(expected_pages)})"
                elif not any(p in expected_pages for p in cited_pages):
                    notes = f"Pages citées {cited_pages} hors des pages attendues {list(expected_pages)}"

            res = {
                "qid": qid,
                "question": question,
                "expected_pages": list(expected_pages),
                "cited_pages": cited_pages,
                "status": out.status,
                "answer": out.answer,
                "is_correct": is_correct,
                "notes": notes,
                "duration_s": round(elapsed, 2)
            }
            results.append(res)
            print(f"  -> QID: {qid} | Pages: {cited_pages} (Exp: {list(expected_pages)}) | Correct: {is_correct} | Time: {elapsed:.1f}s", flush=True)
        except Exception as e:
            print(f"  -> ERROR on {qid}: {e}", flush=True)
            results.append({
                "qid": qid,
                "question": question,
                "expected_pages": list(expected_pages),
                "cited_pages": [],
                "status": "error",
                "answer": str(e),
                "is_correct": False,
                "notes": str(e),
                "duration_s": 0.0
            })

    output_path = "eval/baseline_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\nBaseline saved to {output_path}", flush=True)

if __name__ == "__main__":
    evaluate()
