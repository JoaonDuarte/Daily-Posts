import time
import json
import threading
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
CRON_SECRET = os.environ["CRON_SECRET"]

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
- Retorne APENAS um JSON válido com 3 chaves:
  1. "tema": resumo curto do post
  2. "texto_post": texto completo pronto para o LinkedIn
  3. "prompt_imagem": prompt em INGLÊS descrevendo uma ilustração editorial limpa, minimalista, moderna e tecnológica (estilo flat vector / isometric tech diagram, fundo escuro ou limpo, sem textos longos dentro da imagem) que represente visualmente o conceito técnico do post.
"""

def gerar_conteudo(pilar_do_dia: str) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    Crie uma publicação inédita para o LinkedIn focada especificamente no tema: {pilar_do_dia}.
    Traga um ângulo específico, prático e diferente de introduções genéricas.
    Data de referência para variar o exemplo: {datetime.now().strftime('%d/%m/%Y')}.
    """

    modelos = [
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    ]

    ultimo_erro = None
    for modelo in modelos:
        for tentativa in range(2):
            try:
                response = client.models.generate_content(
                    model=modelo,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        response_mime_type="application/json",
                        temperature=0.85,
                    ),
                )
                return json.loads(response.text)
            except Exception as e:
                ultimo_erro = e
                print(f"Modelo {modelo} indisponível (tentativa {tentativa + 1}/2): {e}")
                time.sleep(3)

    raise ultimo_erro

def gerar_imagem(prompt_imagem: str) -> bytes | None:
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        result = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=f"{prompt_imagem}. Clean modern software engineering editorial illustration, minimal, high contrast, no gibberish text, 16:9 aspect ratio.",
            config=types.GenerateImagesConfig(
                number_of_images=1,
                output_mime_type="image/jpeg",
                aspect_ratio="16:9",
            ),
        )
        return result.generated_images[0].image.image_bytes
    except Exception as e:
        print(f"Aviso: falha ao gerar imagem ({e}). Seguindo apenas com texto.")
        return None

def upload_imagem_linkedin(image_bytes: bytes) -> str | None:
    try:
        # Passo 1: Registrar upload
        register_url = "https://api.linkedin.com/v2/assets?action=registerUpload"
        headers = {
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": "application/json",
        }
        register_payload = {
            "registerUploadRequest": {
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "owner": f"urn:li:person:{PERSON_ID}",
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent",
                    }
                ],
            }
        }
        reg_resp = requests.post(register_url, headers=headers, json=register_payload, timeout=30)
        reg_resp.raise_for_status()
        reg_data = reg_resp.json()

        upload_url = reg_data["value"]["uploadMechanism"][
            "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"
        ]["uploadUrl"]
        asset_urn = reg_data["value"]["asset"]

        # Passo 2: Enviar bytes da imagem
        upload_headers = {
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": "image/jpeg",
        }
        up_resp = requests.put(upload_url, headers=upload_headers, data=image_bytes, timeout=30)
        up_resp.raise_for_status()

        return asset_urn
    except Exception as e:
        print(f"Aviso: falha no upload da imagem ({e}). Seguindo apenas com texto.")
        return None

def publicar_linkedin(texto: str, asset_urn: str | None = None):
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {LINKEDIN_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }

    if asset_urn:
        share_content = {
            "shareCommentary": {"text": texto},
            "shareMediaCategory": "IMAGE",
            "media": [
                {
                    "status": "READY",
                    "description": {"text": "Ilustração técnica sobre Quality Assurance"},
                    "media": asset_urn,
                    "title": {"text": "QA & Software Testing"},
                }
            ],
        }
    else:
        share_content = {
            "shareCommentary": {"text": texto},
            "shareMediaCategory": "NONE",
        }

    payload = {
        "author": f"urn:li:person:{PERSON_ID}",
        "lifecycleState": "PUBLISHED",
        "specificContent": {"com.linkedin.ugc.ShareContent": share_content},
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()

def executar_postagem():
    try:
        pilar_hoje = PILARES[datetime.now().weekday()]
        conteudo = gerar_conteudo(pilar_hoje)

        # Limpa eventuais blocos markdown caso o modelo envie ```json ... ```
        if isinstance(conteudo, str):
            conteudo = json.loads(
                conteudo.strip().removeprefix("```json").removesuffix("```").strip()
            )

        asset_urn = None
        image_bytes = gerar_imagem(conteudo.get("prompt_imagem", pilar_hoje))
        if image_bytes:
            asset_urn = upload_imagem_linkedin(image_bytes)

        resultado = publicar_linkedin(conteudo["texto_post"], asset_urn)
        print(f"Post publicado com sucesso | Pilar: {pilar_hoje} | Imagem: {bool(asset_urn)} | ID: {resultado.get('id')}")

    except Exception as e:
        print(f"Erro ao publicar em background: {e}")

@app.route("/postar", methods=["GET", "POST"])
def trigger_post():
    token_recebido = request.args.get("key") or request.headers.get("X-Cron-Secret")
    if token_recebido != CRON_SECRET:
        return "Nao autorizado", 401

    # Dispara a postagem em segundo plano e responde na hora
    threading.Thread(target=executar_postagem).start()
    return "OK", 200

@app.route("/", methods=["GET"])
def health():
    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
