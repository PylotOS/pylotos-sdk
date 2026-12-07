"""PylotOS adaptive multi-display, 6-input & Web Dashboard UI/UX toolkit (`import pylotos.ui as ui`)."""

from pylotos.ui import css, fonts, icons, theme
from pylotos.ui.app import App
from pylotos.ui.canvas import Canvas
from pylotos.ui.components import (
    Button,
    CanvasBox,
    Card,
    Col,
    Component,
    Divider,
    Gauge,
    Grid,
    KeyValue,
    ListView,
    Metric,
    NumberField,
    ProgressBar,
    Row,
    Screen,
    Select,
    Slider,
    Sparkline,
    StatusBadge,
    Switch,
    TextField,
)
from pylotos.ui.css import StyleSheet, hex_to_rgb565, parse_pcss
from pylotos.ui.fonts import draw_text, measure_text
from pylotos.ui.icons import draw_icon
from pylotos.ui.notifications import NotificationManager
from pylotos.ui.profile import DisplayProfile, InputProfile
from pylotos.ui.state import Binding, State
from pylotos.ui.theme import ThemeManager, theme_manager
from pylotos.ui.widgets import (
    ConfirmDialog,
    MenuList,
    TextInputModal,
    draw_footer,
    draw_status_bar,
)

__all__ = [
    "App",
    "Binding",
    "Button",
    "Canvas",
    "CanvasBox",
    "Card",
    "Col",
    "Component",
    "ConfirmDialog",
    "DisplayProfile",
    "Divider",
    "Gauge",
    "Grid",
    "InputProfile",
    "KeyValue",
    "ListView",
    "MenuList",
    "Metric",
    "NotificationManager",
    "NumberField",
    "ProgressBar",
    "Row",
    "Screen",
    "Select",
    "Slider",
    "Sparkline",
    "State",
    "StatusBadge",
    "StyleSheet",
    "Switch",
    "TextField",
    "TextInputModal",
    "ThemeManager",
    "css",
    "draw_footer",
    "draw_icon",
    "draw_status_bar",
    "draw_text",
    "fonts",
    "hex_to_rgb565",
    "icons",
    "measure_text",
    "parse_pcss",
    "theme",
    "theme_manager",
]
