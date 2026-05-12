from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

# 1. Load the model and tokenizer globally (You did this perfectly!)
model_name = "sshleifer/distilbart-cnn-12-6"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSeq2SeqLM.from_pretrained(model_name)

def summarize_text(text, target_length=150):
    """
    Summarize `text` to approximately `target_length` tokens.
    If the text is too short to summarize, it is returned as-is.
    """
    # Don't bother running the model on tiny inputs — return them unchanged
    if len(text.split()) < 30:
        return text.strip()

    # Convert the text into tokens (truncate to the model's max context window)
    inputs = tokenizer(text, return_tensors="pt", max_length=1024, truncation=True)
    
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