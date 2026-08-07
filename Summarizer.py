"""
Summarizer.py — Text Summarization via distilBART with Dynamic Memory Conservation.
Lazy-loads weights via ModelManager to ensure low-RAM systems never OOM.
"""

from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from ModelManager import ModelManager

model_name = "sshleifer/distilbart-cnn-12-6"

def _get_model_and_tokenizer():
    m, t = ModelManager.get_model("seq2seq")
    if m and t:
        return m, t

    # In low-spec mode, unload conflicting models (chat) to free RAM/VRAM
    ModelManager.prepare_for_model("seq2seq")
    dtype = ModelManager.get_torch_dtype()

    print(f"[Summarizer] Loading seq2seq model '{model_name}' (dtype={dtype})...")
    t = AutoTokenizer.from_pretrained(model_name)
    m = AutoModelForSeq2SeqLM.from_pretrained(model_name, torch_dtype=dtype, low_cpu_mem_usage=True)
    
    # Move model to GPU if available
    device = ModelManager.get_device()
    try:
        m.to(device)
    except Exception:
        pass

    ModelManager.register_model("seq2seq", m, t)
    return m, t


def summarize_text(text, target_length=150):
    """
    Summarize `text` to approximately `target_length` tokens.
    If the text is too short to summarize, it is returned as-is.
    """
    # Don't bother running the model on tiny inputs — return them unchanged
    if len(text.split()) < 30:
        return text.strip()

    model, tokenizer = _get_model_and_tokenizer()
    device = ModelManager.get_device()

    # Convert the text into tokens (truncate to the model's max context window)
    inputs = tokenizer(text, return_tensors="pt", max_length=1024, truncation=True)
    try:
        inputs = {k: v.to(device) for k, v in inputs.items()}
    except Exception:
        pass
    
    # Calculate a smart minimum so it doesn't give 1-sentence answers
    min_len = max(30, int(target_length * 0.3))

    # Generate the summary
    outputs = model.generate(
        inputs["input_ids"],
        max_new_tokens=target_length,   # Controlled by the UI slider
        min_length=min_len,
        length_penalty=2.0,
        num_beams=2,                    # Kept at 2 to save RAM (was 6)
        no_repeat_ngram_size=3,
        early_stopping=True
    )
    
    # Decode back to English
    summary = tokenizer.decode(outputs[0], skip_special_tokens=True)
    return summary