import base64
import math
import os
from io import BytesIO
from urllib.parse import quote

import numpy as np
import requests
import torch
from PIL import Image


DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"


def _get_api_key() -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "OPENAI_API_KEY is not set. Please set it before using JAS OpenAI nodes."
        )
    return api_key


def _get_gemini_api_key() -> str:
    api_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
    )
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. Please set GEMINI_API_KEY or GOOGLE_API_KEY before using JAS Gemini nodes."
        )
    return api_key


def _get_openrouter_api_key() -> str:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "OPENROUTER_API_KEY is not set. Please set it before using JAS OpenRouter nodes."
        )
    return api_key


def _get_headers() -> dict:
    return {
        "Authorization": f"Bearer {_get_api_key()}",
    }


def _get_openrouter_headers() -> dict:
    return {
        "Authorization": f"Bearer {_get_openrouter_api_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://localhost",
        "X-OpenRouter-Title": "comfyui_jas_nodes",
    }


def _validate_string(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must not be empty")
    return value.strip()


def _normalize_base_url(base_url: str, default_url: str) -> str:
    return (base_url or default_url).strip().rstrip("/")


def _build_openai_images_url(base_url: str, operation: str) -> str:
    normalized = _normalize_base_url(base_url, DEFAULT_OPENAI_BASE_URL)
    if normalized.endswith(f"/images/{operation}"):
        return normalized
    if normalized.endswith("/images"):
        return f"{normalized}/{operation}"
    return f"{normalized}/images/{operation}"


def _build_gemini_url(base_url: str, model: str) -> str:
    normalized = _normalize_base_url(base_url, DEFAULT_GEMINI_BASE_URL)
    return f"{normalized}/{quote(model, safe='')}:generateContent?key={_get_gemini_api_key()}"


def _build_openrouter_url(base_url: str) -> str:
    return _normalize_base_url(base_url, DEFAULT_OPENROUTER_BASE_URL)


def _resolve_size(size: str, model: str, custom_width: int, custom_height: int) -> str:
    if size == "Custom":
        if model != "gpt-image-2":
            raise ValueError("Custom size is only supported for gpt-image-2")
        if custom_width % 16 != 0 or custom_height % 16 != 0:
            raise ValueError("Custom width and height must be multiples of 16")
        if min(custom_width, custom_height) <= 0:
            raise ValueError("Custom width and height must be positive")
        if max(custom_width, custom_height) > 3840:
            raise ValueError("Custom width and height must be <= 3840")
        ratio = max(custom_width, custom_height) / min(custom_width, custom_height)
        if ratio > 3:
            raise ValueError("Custom size aspect ratio must not exceed 3:1")
        total_pixels = custom_width * custom_height
        if not 655360 <= total_pixels <= 8294400:
            raise ValueError(
                "Custom size total pixels must be between 655360 and 8294400"
            )
        return f"{custom_width}x{custom_height}"

    if model in ("gpt-image-1", "gpt-image-1.5"):
        allowed_sizes = {"auto", "1024x1024", "1024x1536", "1536x1024"}
        if size not in allowed_sizes:
            raise ValueError(
                f"Size '{size}' is not supported for {model}; use one of {sorted(allowed_sizes)}"
            )
    return size


def _validate_background(model: str, background: str) -> None:
    if model == "gpt-image-2" and background == "transparent":
        raise ValueError("Transparent background is not supported by gpt-image-2")


def _tensor_to_png_bytes(image_tensor: torch.Tensor) -> BytesIO:
    image_np = image_tensor.detach().cpu().numpy()
    image_np = np.clip(image_np * 255.0, 0, 255).astype(np.uint8)
    image = Image.fromarray(image_np)
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output


def _tensor_to_base64_png(image_tensor: torch.Tensor) -> str:
    return base64.b64encode(_tensor_to_png_bytes(image_tensor).getvalue()).decode(
        "utf-8"
    )


def _get_image_dimensions(images: torch.Tensor) -> tuple[int, int]:
    if images.shape[0] < 1:
        raise ValueError("At least one image is required")

    first_height = int(images.shape[1])
    first_width = int(images.shape[2])
    for index in range(1, images.shape[0]):
        height = int(images.shape[1])
        width = int(images.shape[2])
        if height != first_height or width != first_width:
            raise ValueError(
                "All input images must have the same width and height when using source image sizing"
            )
    return first_width, first_height


def _format_aspect_ratio(width: int, height: int) -> str:
    divisor = math.gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def _build_mask_png(mask_tensor: torch.Tensor, image_shape: tuple) -> BytesIO:
    if mask_tensor.shape[1:] != image_shape[1:-1]:
        raise ValueError("Mask and image must be the same size")
    _, height, width = mask_tensor.shape
    rgba_mask = torch.zeros(height, width, 4, device="cpu")
    rgba_mask[:, :, 3] = 1 - mask_tensor.squeeze().cpu()
    return _tensor_to_png_bytes(rgba_mask)


def _append_image_files(files: list, image: torch.Tensor) -> None:
    batch_size = image.shape[0]
    for index in range(batch_size):
        png_bytes = _tensor_to_png_bytes(image[index])
        field_name = "image" if batch_size == 1 else "image[]"
        files.append((field_name, (f"image_{index}.png", png_bytes, "image/png")))


def _decode_response_image(item: dict) -> Image.Image:
    if item.get("b64_json"):
        return Image.open(BytesIO(base64.b64decode(item["b64_json"]))).convert("RGBA")
    if item.get("url"):
        response = requests.get(item["url"], timeout=180)
        response.raise_for_status()
        return Image.open(BytesIO(response.content)).convert("RGBA")
    raise ValueError("OpenAI did not return image data")


def _decode_image_url_to_pil(url: str) -> Image.Image:
    if url.startswith("data:image/"):
        _, encoded = url.split(",", 1)
        return Image.open(BytesIO(base64.b64decode(encoded))).convert("RGBA")
    response = requests.get(url, timeout=180)
    response.raise_for_status()
    return Image.open(BytesIO(response.content)).convert("RGBA")


def _response_to_tensor(payload: dict) -> torch.Tensor:
    data = payload.get("data")
    if not data:
        raise ValueError(f"OpenAI returned no images: {payload}")

    tensors = []
    for item in data:
        image = _decode_response_image(item)
        arr = np.asarray(image).astype(np.float32) / 255.0
        tensors.append(torch.from_numpy(arr))
    return torch.stack(tensors, dim=0)


def _collect_gemini_text(payload: dict) -> str:
    texts = []
    for candidate in payload.get("candidates", []) or []:
        content = candidate.get("content") or {}
        for part in content.get("parts", []) or []:
            text = part.get("text")
            if text:
                texts.append(text)
    return "\n".join(texts).strip()


def _gemini_response_to_tensor(payload: dict) -> torch.Tensor:
    tensors = []
    for candidate in payload.get("candidates", []) or []:
        content = candidate.get("content") or {}
        for part in content.get("parts", []) or []:
            inline_data = part.get("inlineData") or {}
            data = inline_data.get("data")
            mime_type = inline_data.get("mimeType", "")
            if data and str(mime_type).startswith("image/"):
                image = Image.open(BytesIO(base64.b64decode(data))).convert("RGBA")
                arr = np.asarray(image).astype(np.float32) / 255.0
                tensors.append(torch.from_numpy(arr))

    if not tensors:
        message = _collect_gemini_text(payload)
        if message:
            raise ValueError(
                f"Gemini did not return an image. Model response: {message}"
            )
        raise ValueError(f"Gemini did not return an image: {payload}")
    return torch.stack(tensors, dim=0)


def _openrouter_response_to_tensor(payload: dict) -> torch.Tensor:
    tensors = []
    text_messages = []
    for choice in payload.get("choices", []) or []:
        message = choice.get("message") or {}
        for image_item in message.get("images", []) or []:
            image_url = (image_item.get("image_url") or {}).get("url")
            if image_url:
                image = _decode_image_url_to_pil(image_url)
                arr = np.asarray(image).astype(np.float32) / 255.0
                tensors.append(torch.from_numpy(arr))

        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                image_url = (part.get("image_url") or {}).get("url")
                if part.get("type") == "image_url" and image_url:
                    image = _decode_image_url_to_pil(image_url)
                    arr = np.asarray(image).astype(np.float32) / 255.0
                    tensors.append(torch.from_numpy(arr))

        elif isinstance(content, str) and content.strip():
            text_messages.append(content.strip())

    if not tensors:
        if text_messages:
            joined = "\n\n".join(text_messages)
            raise ValueError(
                f"OpenRouter returned text instead of an image. The model likely refused or answered in text only: {joined}"
            )
        raise ValueError(f"OpenRouter did not return an image: {payload}")
    return torch.stack(tensors, dim=0)


def _raise_for_openai_error(response: requests.Response) -> None:
    try:
        payload = response.json()
    except Exception:
        payload = response.text
    raise RuntimeError(
        f"OpenAI request failed with status {response.status_code}: {payload}"
    )


def _raise_for_gemini_error(response: requests.Response) -> None:
    try:
        payload = response.json()
    except Exception:
        payload = response.text
    raise RuntimeError(
        f"Gemini request failed with status {response.status_code}: {payload}"
    )


def _raise_for_openrouter_error(response: requests.Response) -> None:
    try:
        payload = response.json()
    except Exception:
        payload = response.text
    raise RuntimeError(
        f"OpenRouter request failed with status {response.status_code}: {payload}"
    )


def _post_json(payload: dict, base_url: str) -> dict:
    response = requests.post(
        _build_openai_images_url(base_url, "generations"),
        headers=_get_headers(),
        json=payload,
        timeout=600,
    )
    if not response.ok:
        _raise_for_openai_error(response)
    return response.json()


def _post_multipart(data: dict, files: list, base_url: str) -> dict:
    response = requests.post(
        _build_openai_images_url(base_url, "edits"),
        headers=_get_headers(),
        data=data,
        files=files,
        timeout=600,
    )
    if not response.ok:
        _raise_for_openai_error(response)
    return response.json()


def _post_gemini(payload: dict, base_url: str, model: str) -> dict:
    response = requests.post(
        _build_gemini_url(base_url, model),
        json=payload,
        timeout=600,
    )
    if not response.ok:
        _raise_for_gemini_error(response)
    return response.json()


def _post_openrouter(payload: dict, base_url: str) -> dict:
    response = requests.post(
        _build_openrouter_url(base_url),
        headers=_get_openrouter_headers(),
        json=payload,
        timeout=600,
    )
    if not response.ok:
        _raise_for_openrouter_error(response)
    return response.json()


def _gemini_parts_from_images(images: torch.Tensor) -> list[dict]:
    parts = []
    for index in range(images.shape[0]):
        mime_type = "image/png"
        parts.append(
            {
                "inlineData": {
                    "mimeType": mime_type,
                    "data": _tensor_to_base64_png(images[index]),
                }
            }
        )
    return parts


def _build_gemini_payload(
    prompt: str,
    aspect_ratio: str,
    resolution: str,
    images: torch.Tensor | None = None,
    system_prompt: str = "",
    response_modalities: str = "IMAGE",
) -> dict:
    parts = [{"text": prompt}]
    if images is not None:
        parts.extend(_gemini_parts_from_images(images))

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": parts,
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"]
            if response_modalities == "IMAGE"
            else ["TEXT", "IMAGE"],
            "imageConfig": {
                "imageSize": resolution,
            },
        },
    }

    if aspect_ratio != "auto":
        payload["generationConfig"]["imageConfig"]["aspectRatio"] = aspect_ratio

    if system_prompt.strip():
        payload["systemInstruction"] = {
            "role": "user",
            "parts": [{"text": system_prompt.strip()}],
        }

    return payload


def _build_openrouter_content(
    prompt: str, images: torch.Tensor | None = None
) -> list[dict]:
    content: list[dict] = [{"type": "text", "text": prompt}]
    if images is not None:
        for index in range(images.shape[0]):
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/png;base64,{_tensor_to_base64_png(images[index])}",
                        "detail": "auto",
                    },
                }
            )
    return content


def _build_openrouter_payload(
    prompt: str,
    model: str,
    aspect_ratio: str,
    quality: str,
    images: torch.Tensor | None = None,
    system_prompt: str = "",
    seed: int = 0,
    preserve_source_size: bool = False,
) -> dict:
    messages = []
    if system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()})
    messages.append(
        {
            "role": "user",
            "content": _build_openrouter_content(prompt, images),
        }
    )

    payload = {
        "model": model,
        "modalities": ["text", "image"],
        "messages": messages,
        "image_config": {
            "aspect_ratio": aspect_ratio,
            "quality": quality,
        },
    }

    if preserve_source_size:
        if images is None:
            raise ValueError("preserve_source_size requires an input image")
        width, height = _get_image_dimensions(images)
        payload["image_config"]["aspect_ratio"] = _format_aspect_ratio(width, height)
        payload["image_config"]["size"] = f"{width}x{height}"

    if seed:
        payload["seed"] = seed
    return payload


class JASOpenAITextToImage:
    CATEGORY = "jas/OpenAI"
    FUNCTION = "generate"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_OPENAI_BASE_URL}),
                "model": (
                    ("gpt-image-1", "gpt-image-1.5", "gpt-image-2"),
                    {"default": "gpt-image-2"},
                ),
                "quality": (("low", "medium", "high"), {"default": "low"}),
                "background": (("auto", "opaque", "transparent"), {"default": "auto"}),
                "size": (
                    (
                        "auto",
                        "1024x1024",
                        "1024x1536",
                        "1536x1024",
                        "2048x2048",
                        "2048x1152",
                        "1152x2048",
                        "3840x2160",
                        "2160x3840",
                        "Custom",
                    ),
                    {"default": "auto"},
                ),
                "custom_width": (
                    "INT",
                    {"default": 1024, "min": 1024, "max": 3840, "step": 16},
                ),
                "custom_height": (
                    "INT",
                    {"default": 1024, "min": 1024, "max": 3840, "step": 16},
                ),
                "n": ("INT", {"default": 1, "min": 1, "max": 8, "step": 1}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
            }
        }

    def generate(
        self,
        prompt,
        base_url,
        model,
        quality,
        background,
        size,
        custom_width,
        custom_height,
        n,
        seed,
    ):
        _validate_string(prompt, "prompt")
        _validate_background(model, background)
        resolved_size = _resolve_size(size, model, custom_width, custom_height)

        payload = {
            "prompt": prompt,
            "model": model,
            "quality": quality,
            "background": background,
            "size": resolved_size,
            "n": n,
        }

        if seed:
            payload["user"] = f"seed:{seed}"

        response_payload = _post_json(payload, base_url)
        return (_response_to_tensor(response_payload),)


class JASOpenAIImageEdit:
    CATEGORY = "jas/OpenAI"
    FUNCTION = "edit"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_OPENAI_BASE_URL}),
                "model": (
                    ("gpt-image-1", "gpt-image-1.5", "gpt-image-2"),
                    {"default": "gpt-image-2"},
                ),
                "quality": (("low", "medium", "high"), {"default": "low"}),
                "background": (("auto", "opaque", "transparent"), {"default": "auto"}),
                "size": (
                    (
                        "auto",
                        "1024x1024",
                        "1024x1536",
                        "1536x1024",
                        "2048x2048",
                        "2048x1152",
                        "1152x2048",
                        "3840x2160",
                        "2160x3840",
                        "Custom",
                    ),
                    {"default": "auto"},
                ),
                "custom_width": (
                    "INT",
                    {"default": 1024, "min": 1024, "max": 3840, "step": 16},
                ),
                "custom_height": (
                    "INT",
                    {"default": 1024, "min": 1024, "max": 3840, "step": 16},
                ),
                "n": ("INT", {"default": 1, "min": 1, "max": 8, "step": 1}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
            },
            "optional": {
                "mask": ("MASK",),
            },
        }

    def edit(
        self,
        image,
        prompt,
        base_url,
        model,
        quality,
        background,
        size,
        custom_width,
        custom_height,
        n,
        seed,
        mask=None,
    ):
        _validate_string(prompt, "prompt")
        _validate_background(model, background)
        resolved_size = _resolve_size(size, model, custom_width, custom_height)

        files = []
        _append_image_files(files, image)

        if mask is not None:
            if image.shape[0] != 1:
                raise ValueError(
                    "Mask is only supported when exactly one input image is provided"
                )
            mask_png = _build_mask_png(mask, image.shape)
            files.append(("mask", ("mask.png", mask_png, "image/png")))

        data = {
            "prompt": prompt,
            "model": model,
            "quality": quality,
            "background": background,
            "size": resolved_size,
            "n": str(n),
        }

        if seed:
            data["user"] = f"seed:{seed}"

        response_payload = _post_multipart(data, files, base_url)
        return (_response_to_tensor(response_payload),)


class JASGeminiNanoBananaTextToImage:
    CATEGORY = "jas/Gemini"
    FUNCTION = "generate"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_GEMINI_BASE_URL}),
                "model": (
                    ("gemini-3.1-flash-image-preview",),
                    {"default": "gemini-3.1-flash-image-preview"},
                ),
                "aspect_ratio": (
                    (
                        "auto",
                        "1:1",
                        "2:3",
                        "3:2",
                        "3:4",
                        "4:3",
                        "4:5",
                        "5:4",
                        "9:16",
                        "16:9",
                        "21:9",
                    ),
                    {"default": "1:1"},
                ),
                "resolution": (("1K", "2K", "4K"), {"default": "1K"}),
                "response_modalities": (("IMAGE", "IMAGE+TEXT"), {"default": "IMAGE"}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
                "system_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "Generate high-quality images that follow the user's prompt closely.",
                    },
                ),
            }
        }

    def generate(
        self,
        prompt,
        base_url,
        model,
        aspect_ratio,
        resolution,
        response_modalities,
        seed,
        system_prompt,
    ):
        _validate_string(prompt, "prompt")
        payload = _build_gemini_payload(
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            images=None,
            system_prompt=system_prompt,
            response_modalities=response_modalities,
        )
        if seed:
            payload.setdefault("generationConfig", {})["seed"] = seed
        response_payload = _post_gemini(payload, base_url, model)
        return (_gemini_response_to_tensor(response_payload),)


class JASGeminiNanoBananaImageEdit:
    CATEGORY = "jas/Gemini"
    FUNCTION = "edit"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_GEMINI_BASE_URL}),
                "model": (
                    ("gemini-3.1-flash-image-preview",),
                    {"default": "gemini-3.1-flash-image-preview"},
                ),
                "aspect_ratio": (
                    (
                        "auto",
                        "1:1",
                        "2:3",
                        "3:2",
                        "3:4",
                        "4:3",
                        "4:5",
                        "5:4",
                        "9:16",
                        "16:9",
                        "21:9",
                    ),
                    {"default": "auto"},
                ),
                "resolution": (("1K", "2K", "4K"), {"default": "1K"}),
                "response_modalities": (("IMAGE", "IMAGE+TEXT"), {"default": "IMAGE"}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
                "system_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "Edit the input image according to the user's instruction while preserving important visual identity where possible.",
                    },
                ),
            }
        }

    def edit(
        self,
        image,
        prompt,
        base_url,
        model,
        aspect_ratio,
        resolution,
        response_modalities,
        seed,
        system_prompt,
    ):
        _validate_string(prompt, "prompt")
        payload = _build_gemini_payload(
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            images=image,
            system_prompt=system_prompt,
            response_modalities=response_modalities,
        )
        if seed:
            payload.setdefault("generationConfig", {})["seed"] = seed
        response_payload = _post_gemini(payload, base_url, model)
        return (_gemini_response_to_tensor(response_payload),)


class JASOpenRouterTextToImage:
    CATEGORY = "jas/OpenRouter"
    FUNCTION = "generate"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_OPENROUTER_BASE_URL}),
                "model": (
                    (
                        "openai/gpt-5.4-image-2",
                        "google/gemini-3.1-flash-image-preview",
                    ),
                    {"default": "openai/gpt-5.4-image-2"},
                ),
                "aspect_ratio": (
                    (
                        "source",
                        "1:1",
                        "2:3",
                        "3:2",
                        "3:4",
                        "4:3",
                        "4:5",
                        "5:4",
                        "9:16",
                        "16:9",
                        "21:9",
                    ),
                    {"default": "1:1"},
                ),
                "quality": (("low", "medium", "high"), {"default": "medium"}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
                "system_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "Generate a high-quality image that follows the user's prompt closely.",
                    },
                ),
            }
        }

    def generate(
        self, prompt, base_url, model, aspect_ratio, quality, seed, system_prompt
    ):
        _validate_string(prompt, "prompt")
        payload = _build_openrouter_payload(
            prompt=prompt,
            model=model,
            aspect_ratio=aspect_ratio,
            quality=quality,
            images=None,
            system_prompt=system_prompt,
            seed=seed,
        )
        response_payload = _post_openrouter(payload, base_url)
        return (_openrouter_response_to_tensor(response_payload),)


class JASOpenRouterImageEdit:
    CATEGORY = "jas/OpenRouter"
    FUNCTION = "edit"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "base_url": ("STRING", {"default": DEFAULT_OPENROUTER_BASE_URL}),
                "model": (
                    (
                        "openai/gpt-5.4-image-2",
                        "google/gemini-3.1-flash-image-preview",
                    ),
                    {"default": "openai/gpt-5.4-image-2"},
                ),
                "aspect_ratio": (
                    (
                        "source",
                        "1:1",
                        "2:3",
                        "3:2",
                        "3:4",
                        "4:3",
                        "4:5",
                        "5:4",
                        "9:16",
                        "16:9",
                        "21:9",
                    ),
                    {"default": "1:1"},
                ),
                "quality": (("low", "medium", "high"), {"default": "medium"}),
                "preserve_source_size": ("BOOLEAN", {"default": True}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2147483647, "step": 1}),
                "system_prompt": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "Edit the input image according to the user's request while preserving key subject identity where appropriate.",
                    },
                ),
            }
        }

    def edit(
        self,
        image,
        prompt,
        base_url,
        model,
        aspect_ratio,
        quality,
        preserve_source_size,
        seed,
        system_prompt,
    ):
        _validate_string(prompt, "prompt")
        effective_aspect_ratio = aspect_ratio
        if aspect_ratio == "source":
            effective_aspect_ratio = "1:1"
            preserve_source_size = True
        payload = _build_openrouter_payload(
            prompt=prompt,
            model=model,
            aspect_ratio=effective_aspect_ratio,
            quality=quality,
            images=image,
            system_prompt=system_prompt,
            seed=seed,
            preserve_source_size=preserve_source_size,
        )
        response_payload = _post_openrouter(payload, base_url)
        return (_openrouter_response_to_tensor(response_payload),)


NODE_CLASS_MAPPINGS = {
    "JASOpenAITextToImage": JASOpenAITextToImage,
    "JASOpenAIImageEdit": JASOpenAIImageEdit,
    "JASGeminiNanoBananaTextToImage": JASGeminiNanoBananaTextToImage,
    "JASGeminiNanoBananaImageEdit": JASGeminiNanoBananaImageEdit,
    "JASOpenRouterTextToImage": JASOpenRouterTextToImage,
    "JASOpenRouterImageEdit": JASOpenRouterImageEdit,
}


NODE_DISPLAY_NAME_MAPPINGS = {
    "JASOpenAITextToImage": "JAS OpenAI Text to Image [set OPENAI_API_KEY]",
    "JASOpenAIImageEdit": "JAS OpenAI Image Edit [set OPENAI_API_KEY]",
    "JASGeminiNanoBananaTextToImage": "JAS Nano Banana Text to Image [set GEMINI_API_KEY]",
    "JASGeminiNanoBananaImageEdit": "JAS Nano Banana Image Edit [set GEMINI_API_KEY]",
    "JASOpenRouterTextToImage": "JAS OpenRouter Text to Image [set OPENROUTER_API_KEY]",
    "JASOpenRouterImageEdit": "JAS OpenRouter Image Edit [set OPENROUTER_API_KEY]",
}
