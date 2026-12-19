from urllib.parse import urlsplit

from app.config import cfg


def model_options(timeout):
    options = {
        "model": cfg.llm_model,
        "base_url": cfg.llm_base_url,
        "api_key": cfg.llm_credential,
        "temperature": 0,
        "max_retries": 0,
        "timeout": timeout,
    }
    if (
        cfg.llm_model.startswith("deepseek-")
        or urlsplit(cfg.llm_base_url).hostname == "api.deepseek.com"
    ):
        options["extra_body"] = {"thinking": {"type": "disabled"}}
    return options
