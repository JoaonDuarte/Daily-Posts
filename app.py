import io
import json
import os
import textwrap
import threading
import time
import traceback
from datetime import datetime

import requests
from flask import Flask, jsonify, request
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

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
    6: "Pilar C ou B - Caso prático real combinando validação de API com conferência de dados no PostgreSQL",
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
- Retorne APENAS um JSON válido com 2 chaves:
  1. "tema": título curto e objetivo (até 8 palavras) para aparecer no card visual do post
  2. "texto_post": texto completo pronto para o LinkedIn
"""


def gerar_conteudo(pilar_do_dia: str) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    Crie uma publicação inédita para o LinkedIn focada especificamente no tema: {pilar_do_dia}.
    Traga um ângulo específico, prático e diferente de introduções genéricas.
    Data de referência para variar o exemplo: {datetime.now().strftime('%d/%m/%Y')}.
    """

    modelos = [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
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
                texto_limpo = response.text.strip()
                if texto_limpo.startswith("```"):
                    texto_limpo = (
                        texto_limpo.removeprefix("```json")
                        .removeprefix("```")
                        .removesuffix("```")
                        .strip()
                    )
                return json.loads(texto_limpo)
            except Exception as e:
                ultimo_erro = e
                print(f"Modelo {modelo} indisponível (tentativa {tentativa + 1}/2): {e}")
                time.sleep(3)

    raise ultimo_erro


def gerar_imagem_card(titulo: str, subtitulo: str, itens_card: list, pilar: str) -> bytes | None:
    try:
        largura, altura = 1200, 675  # 16:9 mais equilibrado no feed
        img = Image.new("RGB", (largura, altura), color="#0B0F19")
        draw = ImageDraw.Draw(img)

        # Grade sutil de fundo (visual técnico/blueprint)
        for x in range(0, largura, 48):
            draw.line([(x, 0), (x, altura)], fill="#111827", width=1)
        for y in range(0, altura, 48):
            draw.line([(0, y), (largura, y)], fill="#111827", width=1)

        # Carrega fontes
        try:
            font_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
            font_titulo = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
            font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
            font_item = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 23)
            font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
        except Exception:
            font_tag = font_titulo = font_sub = font_item = font_footer = ImageFont.load_default()

        # Moldura de janela moderna (card principal)
        draw.rounded_rectangle([48, 42, largura - 48, altura - 42], radius=20, fill="#0F172A", outline="#1E293B", width=2)

        # Barra superior estilo IDE / Terminal
        draw.rounded_rectangle([48, 42, largura - 48, 92], radius=20, fill="#1E293B")
        draw.rectangle([48, 72, largura - 48, 92], fill="#1E293B")
        draw.ellipse([78, 60, 92, 74], fill="#EF4444")
        draw.ellipse([102, 60, 116, 74], fill="#F59E0B")
        draw.ellipse([126, 60, 140, 74], fill="#10B981")

        # Badge do Pilar na barra superior
        tag_texto = pilar.split("-")[0].strip().upper() if "-" in pilar else "QA & BACKEND"
        draw.text((168, 56), f"{tag_texto}  //  CHECKLIST TÉCNICO", fill="#94A3B8", font=font_tag)

        # Título principal
        y = 128
        for linha in textwrap.wrap(titulo, width=34)[:2]:
            draw.text((88, y), linha, fill="#F8FAFC", font=font_titulo)
            y += 56

        # Subtítulo
        if subtitulo:
            y += 6
            for linha in textwrap.wrap(subtitulo, width=58)[:2]:
                draw.text((88, y), linha, fill="#94A3B8", font=font_sub)
                y += 32

        # Blocos / Cards dos 3 itens
        y_box = max(y + 24, 320)
        for idx, item in enumerate(itens_card[:3], start=1):
            draw.rounded_rectangle(
                [88, y_box, largura - 88, y_box + 66],
                radius=12,
                fill="#111C31",
                outline="#233554",
                width=2,
            )
            # Número/accent em ciano
            draw.rounded_rectangle([104, y_box + 15, 144, y_box + 51], radius=8, fill="#0284C7")
            draw.text((117, y_box + 20), str(idx), fill="#FFFFFF", font=font_tag)
            draw.text((164, y_box + 20), item[:62], fill="#E2E8F0", font=font_item)
            y_box += 82

        # Rodapé
        draw.text(
            (88, altura - 88),
            "Quality Assurance  •  API Testing  •  PostgreSQL  •  Backend",
            fill="#64748B",
            font=font_footer,
        )

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception as e:
        print(f"Aviso: falha ao gerar card ({e}). Seguindo apenas com texto.")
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

        # Passo 2: Enviar bytes da imagem detectando PNG ou JPEG automaticamente
        content_type = "image/png" if image_bytes.startswith(b"\x89PNG") else "image/jpeg"
        upload_headers = {
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": content_type,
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
        print("Iniciando execução em background...")
        pilar_hoje = PILARES[datetime.now().weekday()]
        conteudo = gerar_conteudo(pilar_hoje)

        if isinstance(conteudo, str):
            conteudo = json.loads(
                conteudo.strip().removeprefix("```json").removesuffix("```").strip()
            )

        asset_urn = None
        image_bytes = gerar_imagem_card(
            conteudo.get("tema", "Quality Assurance na Prática"),
            conteudo.get("subtitulo", ""),
            conteudo.get("itens_card", []),
            pilar_hoje,
        )
        if image_bytes:
            print(f"Card gerado ({len(image_bytes)} bytes). Enviando ao LinkedIn...")
            asset_urn = upload_imagem_linkedin(image_bytes)
        else:
            print("Sem imagem gerada. Publicando apenas texto.")

        resultado = publicar_linkedin(conteudo["texto_post"], asset_urn)
        print(
            f"Post publicado com sucesso | Pilar: {pilar_hoje} | Imagem: {bool(asset_urn)} | ID: {resultado.get('id')}"
        )

    except Exception as e:
        print(f"ERRO ao publicar em background: {e}")
        traceback.print_exc()


@app.route("/postar", methods=["GET", "POST"])
def trigger_post():
    token_recebido = request.args.get("key") or request.headers.get("X-Cron-Secret")
    if token_recebido != CRON_SECRET:
        return "Nao autorizado", 401

    threading.Thread(target=executar_postagem).start()
    return "OK", 200


@app.route("/", methods=["GET"])
def health():
    return "OK", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
