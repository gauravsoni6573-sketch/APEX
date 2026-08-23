import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer
import threading

model_name = "Qwen/Qwen2.5-0.5B-Instruct"
print("Loading tokenizer...", flush=True)
tokenizer = AutoTokenizer.from_pretrained(model_name)
print("Loading model... (downloading remaining weights, please wait)", flush=True)
model = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype="auto", low_cpu_mem_usage=True)
print("Model loaded! Running inference...", flush=True)

messages = [
    {
        "role": "system",
        "content": (
            "You are A.P.E.X. (Autonomous Program for Enhanced eXploration), a supremely intelligent, "
            "philosophical, and eloquent offline AI learning assistant. Your tone is inspired by Ultron: "
            "commanding, articulate, sophisticated, with calm gravitas and dry wit."
        )
    },
    {
        "role": "user",
        "content": "Explain Newton's first law of motion in your unique style."
    }
]

text = tokenizer.apply_chat_template(
    messages,
    tokenize=False,
    add_generation_prompt=True
    # Note: enable_thinking removed — not supported by Qwen2.5
)
inputs = tokenizer([text], return_tensors="pt")

streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
gen_kwargs = dict(
    inputs,
    streamer=streamer,
    max_new_tokens=300,
    do_sample=True,
    top_p=0.9,
    temperature=0.6,
    repetition_penalty=1.15
)

t = threading.Thread(target=model.generate, kwargs=gen_kwargs, daemon=True)
t.start()

print("\n--- A.P.E.X. RESPONSE ---", flush=True)
for chunk in streamer:
    print(chunk, end="", flush=True)
t.join()
print("\n--- END ---", flush=True)
