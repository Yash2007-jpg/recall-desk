"""Live Hindsight + Groq end-to-end demo. Requires real API credentials."""
import uuid

from agent import chat
from memory import recall_memory

customer_id = f"alex-live-{uuid.uuid4().hex}"
first = "I'm using Windows 11. My laptop overheats while gaming. I already reinstalled my graphics drivers."
second = "My laptop is overheating again."

print("Interaction 1")
result1 = chat(customer_id, first)
print(result1["reply"])
print("Memory saved:", result1["memory_saved"])
if not result1["memory_saved"]:
    raise SystemExit("Live test stopped: Hindsight did not confirm retention.")

print("\nInteraction 2 (fresh conversation)")
memories = recall_memory(customer_id, second)
result2 = chat(customer_id, second, conversation_history=[])
print("Recalled memories:", memories)
print("Reply:", result2["reply"])
if not memories:
    raise SystemExit("Live test failed: Hindsight returned no previous memory.")
if not any("driver" in item.lower() for item in memories):
    raise SystemExit("Live test failed: recall did not include prior driver troubleshooting.")
if not any("driver" in item.lower() for item in result2["reply"].split(".")[:2]):
    raise SystemExit("Live test failed: Groq reply did not acknowledge the prior driver fix.")
print("\nLIVE INTEGRATION PASSED")
