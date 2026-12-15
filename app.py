import json
import os
from datetime import datetime
import requests
from flask import Flask, request, jsonify
from google import genai
from google.genai import types

app = Flask(__name__)

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"]
PERSON_ID = os.environ["LINKEDIN_PERSON_ID"]
CRON_SECRET = os.environ["CRON_SECRET"] # Senha que você vai criar

PILARES = {
    0: "Pilar A - Manual Testing & QA (Testes Exploratórios, Risk-Based Testing, Root Cause Analysis, Estratégia de Testes)",
    1: "Pilar B - API Testing & Backend (REST APIs, Status Codes, Postman, Negative Testing, Boundary Value Analysis, IDOR)",
    2: "Pilar C - SQL & Database Testing (PostgreSQL, JOINs, CTEs, Integridade de Dados, Triggers, Investigação de defeitos no banco)",
    3: "Pilar D - QA & Desenvolvimento (Linux, Shell Script, Golang, CI/CD, Git, Shift-Left Testing, Automação)",
    4: "Pilar E - Comunicação & Liderança QA (Reporte de bugs técnico, Critérios de aceitação, Colaboração QA e Devs)",
    5: "Pilar F - Reflexões & Carreira QA (Evolução de QA Manual para QA Técnico, Pensamento crítico, Erros comuns)",
    6: "Pilar C ou B - Caso prático real combinando validação de API com conferência de dados no PostgreSQL"
}

SYSTEM_INSTRUCTION = """
Você é um estrategista de conteúdo técnico para LinkedIn especializado em Quality Assurance (QA), Backend, API Testing e Database Testing.

PERFIL DO AUTOR (NUNCA INVENTE EXPERIÊNCIAS FORA DISSO):
- Atua com QA desde 2022, com experiência em 3 empresas, predominantemente em testes manuais.
- Bons conhecimentos em SQL e PostgreSQL, testes de API, Postman, análise de dados e Power BI.
- Conhecimentos em Linux, Shell Script e Golang. Cursando ADS.
- Objetivo: evoluir para QA Backend, API Testing, Database Testing e automação, mantendo forte comunicação e liderança técnica.

REGRAS DO POST:
- Idioma: Português (Brasil), tom natural entre pares de tecnologia (mantenha termos técnicos padrão em inglês como endpoint, payload, query, deploy, shift-left).
- Vá direto ao ponto com exemplos práticos, cenários reais ou trechos curtos de código/SQL quando fizer sentido.
- Sem clichês motivacionais, sem parecer texto de IA, sem começar com "Você sabia que...?".
- Parágrafos curtos, escaneáveis, emojis com moderação e 3 a 5 hashtags relevantes no final.
- Retorne APENAS um JSON válido: {"tema": "resumo curto", "texto_post": "texto completo"}
"""

def gerar_post(pilar_do_dia: str) -> str:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    Crie uma publicação inédita para o LinkedIn focada especificamente no tema: {pilar_do_dia}.
    Traga um ângulo específico, prático e diferente de introduções genéricas.
    Data de referência para variar o exemplo: {datetime.now().strftime('%d/%m/%Y')}.
    """
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            temperature=0.85,
        ),
    )
    dados = json.loads(response.text)
    return dados["texto_post"]

def publicar_linkedin(texto: str):
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {LINKEDIN_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }
    payload = {
        "author": f"urn:li:person:{PERSON_ID}",
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": texto},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()

@app.route("/postar", methods=["GET", "POST"])
def trigger_post():
    token_recebido = request.args.get("key") or request.headers.get("X-Cron-Secret")
    if token_recebido != CRON_SECRET:
        return jsonify({"erro": "Não autorizado"}), 401

    pilar_hoje = PILARES[datetime.now().weekday()]
    texto_post = gerar_post(pilar_hoje)
    resultado = publicar_linkedin(texto_post)

    return jsonify({"status": "publicado", "pilar": pilar_hoje, "id": resultado.get("id")}), 200

@app.route("/", methods=["GET"])
def health():
    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
