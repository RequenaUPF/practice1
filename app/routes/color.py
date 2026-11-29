"""POST /color/rgb-to-yuv (and the inverse): JSON in, JSON out."""
from typing import List

from fastapi import APIRouter
from pydantic import BaseModel, Field

from services.color import ColorTranslator

router = APIRouter(prefix="/color", tags=["color"])
ct = ColorTranslator()

Byte = Field(..., ge=0, le=255)


class RGB(BaseModel):
    r: int = Byte
    g: int = Byte
    b: int = Byte


class YUV(BaseModel):
    y: int = Byte
    u: int = Byte
    v: int = Byte


class RGBList(BaseModel):
    pixels: List[RGB] = Field(..., min_length=1, max_length=10000,
                              examples=[[{"r": 255, "g": 0, "b": 0}, {"r": 0, "g": 0, "b": 255}]])


class YUVList(BaseModel):
    pixels: List[YUV] = Field(..., min_length=1, max_length=10000)


@router.post("/rgb-to-yuv", response_model=YUVList)
def rgb_to_yuv(body: RGBList):
    """BT.601 full range (the one JPEG/JFIF uses). U and V are centred on 128."""
    arr = [[p.r, p.g, p.b] for p in body.pixels]
    yuv = ct.rgb_to_yuv(arr).tolist()
    return {"pixels": [{"y": y, "u": u, "v": v} for y, u, v in yuv]}


@router.post("/yuv-to-rgb", response_model=RGBList)
def yuv_to_rgb(body: YUVList):
    """Inverse of /color/rgb-to-yuv."""
    arr = [[p.y, p.u, p.v] for p in body.pixels]
    rgb = ct.yuv_to_rgb(arr).tolist()
    return {"pixels": [{"r": r, "g": g, "b": b} for r, g, b in rgb]}
