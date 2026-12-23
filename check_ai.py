"""Optional end-to-end check. Uses a fictional example and the actual local models."""
import asyncio
import sys

import local_ai


async def main():
    found = local_ai.models()
    if not found["online"]:
        print("Open Ollama, then run this check again. Guided mode is available.")
        return 1
    ok = 0
    if found["embed"]:
        try:
            matrix = local_ai.semantic_matrix(["Built a parcel tracking app."],
                                               ["Build a shipment tracking service."], found["embed"])
            if matrix.shape != (1, 1):
                raise ValueError("Unexpected output dimensions")
            print("PASS  MiniLM returned a similarity value.")
            ok += 1
        except local_ai.MODEL_ERRORS as exc:
            print("FAIL  Embedding request", type(exc).__name__)
    else:
        print("MiniLM missing. Run ollama pull all-minilm:l6-v2")
    if found["chat"]:
        try:
            print("Checking chat. The first reply can take a little while.")
            words = []
            async for token in local_ai.generate(found["chat"], "Fictional role. Missing skill is Python.",
                                                 [], "Suggest one small Python project in one sentence."):
                words.append(token)
                print(token, end="", flush=True)
            if not "".join(words).strip():
                raise ValueError("Empty reply")
            print("\nPASS  Received a complete reply from", found["chat"])
            ok += 1
        except local_ai.MODEL_ERRORS as exc:
            print("\nFAIL  Chat request", type(exc).__name__)
    else:
        print("Chat model missing. Run ollama pull qwen2.5:1.5b")
    return 0 if ok == 2 else 1


if __name__ == "__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    raise SystemExit(asyncio.run(main()))
