"""A tiny click-on-image component (Streamlit components v2, ADR-003): shows a PNG and returns
where it was clicked, in pixels of the image as shown, with the shown size. The conversion to
pixels of the file is :func:`printlab.core.units.display_to_full` (MATH §14.3).

All the code is here, inline: no third-party package, nothing loaded from the network.
"""

import base64
import io
from typing import Final, TypedDict

import numpy as np
import streamlit as st
from numpy.typing import NDArray
from PIL import Image

JS: Final = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let img = parentElement.querySelector("img.printlab-click");
  if (!img) {
    img = document.createElement("img");
    img.className = "printlab-click";
    img.style.display = "block";
    img.style.cursor = "crosshair";
    img.draggable = false;
    parentElement.appendChild(img);
  }
  img.style.width = data.width ? data.width + "px" : "100%";
  img.style.maxWidth = "100%";
  img.alt = data.alt || "";
  if (img.dataset.src !== data.src) {
    img.src = data.src;
    img.dataset.src = data.src;
  }
  img.onclick = (event) => {
    const box = img.getBoundingClientRect();
    setTriggerValue("click", {
      x: event.clientX - box.left,
      y: event.clientY - box.top,
      w: box.width,
      h: box.height,
    });
  };
}
"""

_COMPONENT = st.components.v2.component("printlab_clicker", js=JS)


class Click(TypedDict):
    x: float
    y: float
    w: float
    h: float


def png_data_uri(img: NDArray[np.uint8]) -> str:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, format="PNG", compress_level=6)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def clicker(
    img: NDArray[np.uint8], key: str, *, width: int | None = None, alt: str = ""
) -> Click | None:
    """Show ``img`` (8 bit) and return the last click, once (a trigger value), or ``None``.
    ``width``: shown width in CSS px (default: the width of the column)."""
    result = _COMPONENT(
        key=key,
        data={"src": png_data_uri(img), "width": width, "alt": alt},
        on_click_change=lambda: None,
    )
    value = getattr(result, "click", None)
    if not isinstance(value, dict):
        return None
    try:
        click = Click(
            x=float(value["x"]), y=float(value["y"]), w=float(value["w"]), h=float(value["h"])
        )
    except (KeyError, TypeError, ValueError):
        return None
    return click if click["w"] > 0 and click["h"] > 0 else None
