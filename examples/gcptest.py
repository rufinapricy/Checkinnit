from google import genai

client = genai.Client(
    vertexai=True,
    project="project-7ddc8c2a-bd48-424b-871",
    location="us-central1",   # ✅ FIXED
)

response = client.models.generate_content(
    model="gemini-1.5-flash-002",  # ✅ FIXED
    contents="hi",
)

print(response.text)
