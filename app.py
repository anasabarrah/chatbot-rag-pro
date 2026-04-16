import os
import pdfplumber
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
import requests

# ─────────────────────────────────────────
# SETUP
# ─────────────────────────────────────────
app = FastAPI(title="ChatBot RAG Pro")
llm = ChatGroq(
    api_key=os.environ.get("GROQ_API_KEY"),
    model="llama-3.3-70b-versatile"
)

# Stockage en mémoire
document = ""
historique = []

# ─────────────────────────────────────────
# TELEGRAM NOTIFICATION
# ─────────────────────────────────────────
def notif_telegram(message):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message}
        )

# ─────────────────────────────────────────
# RAG CHAIN
# ─────────────────────────────────────────
template = ChatPromptTemplate.from_messages([
    ("system", """Tu es un assistant qui répond UNIQUEMENT 
     en utilisant ce contexte : {contexte}
     Si la réponse n'est pas dans le contexte, dis 'Je ne sais pas'."""),
    MessagesPlaceholder(variable_name="historique"),
    ("human", "{question}")
])

chain = template | llm | StrOutputParser()

# ─────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────
@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    global document
    contenu = await file.read()
    with open("temp.pdf", "wb") as f:
        f.write(contenu)
    with pdfplumber.open("temp.pdf") as pdf:
        document = "".join(page.extract_text() or "" for page in pdf.pages)
    notif_telegram(f"📄 Nouveau PDF uploadé : {file.filename}")
    return {"message": f"PDF chargé ! {len(document)} caractères"}

class Question(BaseModel):
    question: str

@app.post("/chat")
async def chat(q: Question):
    global historique
    if not document:
        return {"reponse": "Uploadez d'abord un PDF !"}
    reponse = chain.invoke({
        "contexte": document[:3000],
        "historique": historique,
        "question": q.question
    })
    historique.append(HumanMessage(content=q.question))
    historique.append(AIMessage(content=reponse))
    notif_telegram(f"❓ Question : {q.question}\n✅ Réponse : {reponse[:100]}...")
    return {"reponse": reponse}

@app.delete("/reset")
async def reset():
    global historique, document
    historique = []
    document = ""
    return {"message": "Conversation réinitialisée !"}

# ─────────────────────────────────────────
# INTERFACE WEB
# ─────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def interface():
    return """
<!DOCTYPE html>
<html>
<head>
    <title>ChatBot RAG Pro</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: Arial; background: #f0f2f5; }
        .container { max-width: 800px; margin: 30px auto; padding: 20px; }
        h1 { color: #1a3a5c; text-align: center; margin-bottom: 20px; }
        .upload-zone { background: white; padding: 20px; border-radius: 10px; 
                       margin-bottom: 20px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .chat-zone { background: white; padding: 20px; border-radius: 10px;
                     box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .messages { height: 400px; overflow-y: auto; margin-bottom: 15px; 
                    padding: 10px; background: #f8f9fa; border-radius: 8px; }
        .msg-user { text-align: right; margin: 8px 0; }
        .msg-bot { text-align: left; margin: 8px 0; }
        .msg-user span { background: #1a3a5c; color: white; padding: 8px 15px; 
                         border-radius: 15px; display: inline-block; max-width: 70%; }
        .msg-bot span { background: #e8f1f8; color: #333; padding: 8px 15px; 
                        border-radius: 15px; display: inline-block; max-width: 70%; }
        .input-zone { display: flex; gap: 10px; }
        input[type=text] { flex: 1; padding: 10px; border: 2px solid #1a3a5c; 
                           border-radius: 8px; font-size: 14px; }
        button { padding: 10px 20px; background: #1a3a5c; color: white; 
                 border: none; border-radius: 8px; cursor: pointer; font-size: 14px; }
        button:hover { background: #2d6a9f; }
        .status { color: green; margin-top: 10px; font-size: 13px; }
        .reset-btn { background: #dc3545; margin-left: 10px; }
    </style>
</head>
<body>
<div class="container">
    <h1>🤖 ChatBot RAG Pro</h1>
    
    <div class="upload-zone">
        <h3>📄 Charger un document</h3>
        <br>
        <input type="file" id="pdfFile" accept=".pdf">
        <button onclick="uploadPDF()">Uploader</button>
        <div class="status" id="uploadStatus"></div>
    </div>
    
    <div class="chat-zone">
        <h3>💬 Chat</h3>
        <br>
        <div class="messages" id="messages">
            <div class="msg-bot">
                <span>👋 Bonjour ! Uploadez un PDF et posez vos questions !</span>
            </div>
        </div>
        <div class="input-zone">
            <input type="text" id="question" placeholder="Posez votre question..." 
                   onkeypress="if(event.key==='Enter') envoyer()">
            <button onclick="envoyer()">Envoyer</button>
            <button class="reset-btn" onclick="reset()">Reset</button>
        </div>
    </div>
</div>

<script>
async function uploadPDF() {
    const file = document.getElementById('pdfFile').files[0];
    if (!file) return alert('Sélectionnez un PDF !');
    const form = new FormData();
    form.append('file', file);
    document.getElementById('uploadStatus').textContent = '⏳ Chargement...';
    const res = await fetch('/upload', {method: 'POST', body: form});
    const data = await res.json();
    document.getElementById('uploadStatus').textContent = '✅ ' + data.message;
}

async function envoyer() {
    const question = document.getElementById('question').value;
    if (!question) return;
    
    ajouterMessage(question, 'user');
    document.getElementById('question').value = '';
    ajouterMessage('⏳ Recherche en cours...', 'bot');
    
    const res = await fetch('/chat', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({question})
    });
    const data = await res.json();
    
    const msgs = document.getElementById('messages');
    msgs.lastChild.remove();
    ajouterMessage(data.reponse, 'bot');
}

async function reset() {
    await fetch('/reset', {method: 'DELETE'});
    document.getElementById('messages').innerHTML = 
        '<div class="msg-bot"><span>🔄 Conversation réinitialisée !</span></div>';
}

function ajouterMessage(texte, type) {
    const msgs = document.getElementById('messages');
    const div = document.createElement('div');
    div.className = `msg-${type}`;
    div.innerHTML = `<span>${texte}</span>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
}
</script>
</body>
</html>
"""