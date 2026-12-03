import pandas as pd
import google.generativeai as genai
import json
import os
import time
VALID_EMOTIONS = ["sadness", "anxiety", "anger", "stress", "neutral"]
def generate_counselor_response(statement_text, model):
    prompt = f"""
You are a caring and empathetic student counselor.
Student says:
"{statement_text}"
Respond:
* 2 to 3 lines only
* supportive and natural
* not robotic
* end with ONE gentle question
"""
    try:
        response = model.generate_content(prompt)
        # Debug: print raw response
        print("RAW RESPONSE:", response)
        # Case 1: Standard text output
        if hasattr(response, "text") and response.text:
            return response.text.strip()
        # Case 2: Gemini structured output
        if hasattr(response, "candidates") and response.candidates:
            parts = response.candidates[0].content.parts
            if parts and hasattr(parts[0], "text"):
                return parts[0].text.strip()
        return None
    except Exception as e:
        print("ERROR:", e)
        return None
def main():
    csv_file = "FullAnxiety.csv"
    output_file = "counselor_dataset.json"
    
    api_key = "YOUR_API_KEY_HERE"
    genai.configure(api_key=api_key)
    
    try:
        model = genai.GenerativeModel("gemini-1.5-flash")
    except Exception as e:
        print(f"Error initializing model: {e}")
        return
    if not os.path.exists(csv_file):
        print(f"Error: {csv_file} not found.")
        return
    try:
        df = pd.read_csv(csv_file)
    except Exception as e:
        print(f"Error reading CSV: {e}")
        return
    if "statement" not in df.columns or "status" not in df.columns:
        print("Error: Required columns 'statement' or 'status' not found in the CSV.")
        return
    df_subset = df.head(30)
    dataset = []
    for index, row in df_subset.iterrows():
        statement_text = row["statement"]
        
        if pd.isna(statement_text) or not str(statement_text).strip():
            print(f"Skipped {index + 1} (Empty statement)")
            continue
            
        statement_text = str(statement_text).strip()
        
        status_emotion = str(row.get("status", "neutral")).strip().lower()
        if status_emotion not in VALID_EMOTIONS:
            status_emotion = "neutral"
            
        response_text = generate_counselor_response(statement_text, model)
        
        if response_text:
            dataset.append({
                "input": statement_text,
                "response": response_text,
                "emotion": status_emotion
            })
            print(f"Done {index + 1}")
        else:
            print(f"Failed {index + 1}")
            
        time.sleep(1)
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(dataset, f, indent=4, ensure_ascii=False)
        print(f"\nSaved {len(dataset)} items to {output_file}")
    except Exception as e:
        print(f"Error saving JSON: {e}")
if __name__ == "__main__":
    main()