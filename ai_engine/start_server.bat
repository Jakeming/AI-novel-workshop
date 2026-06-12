@echo off
set LLM_API_KEY=sk-9465dc0350d04939b0e1e8c836cad26a
set LLM_BASE_URL=https://api.deepseek.com/v1
set LLM_MODEL=deepseek-chat
set LLM_JSON_MODE=0
set OPENAI_API_KEY=sk-9465dc0350d04939b0e1e8c836cad26a

REM 启用浏览器 AI 模式（无 API Key 时使用）
set LLM_MODE=browser
set FREE_AI_SITE=deepseek

python E:\AI小说\ai_engine\server.py
