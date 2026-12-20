"""Paletas de color de la interfaz: oscura y clara.

Las dos paletas salen de los colores del ícono: berenjena y crema para fondos
y textos, violeta como acento y dorado para lo destacado. Verde, rojo y ámbar
se reservan para las clasificaciones (relevante, redundante, contextual).

Los nombres se conservan de la versión anterior (BLUE es el color de acento,
violeta; SKY es ahora violeta claro) para no cambiar todo el
código que ya los usa. Los textos
secundarios (TEXT2, TEXT3) tienen más contraste que antes: TEXT3 cumple al
menos 4.5:1 sobre el fondo en ambos temas.
"""

# Colores del ícono (icono/zcut_icon.svg): fondo berenjena, crema de las cintas,
# dorado de las tijeras y los tres violetas de la franja inferior.
ICON = dict(INK="#1E1A2B", CREAM="#F2E3C6", GOLD="#F2B441",
            VIOLET="#9B6BFF", VIOLET_MID="#6B3FD4", VIOLET_DEEP="#5B2FB8")

# Franja del encabezado y barras de la animación: dorado → violetas, como el ícono.
GRADIENT = ["#F2B441", "#F2B441", "#9B6BFF", "#6B3FD4", "#5B2FB8"]

DARK = dict(
    NAME="dark",
    BG="#15121F", PANEL="#1E1A2B", PANEL2="#2A2540", BORDER="#3F3859",
    TEXT="#F8F2E6", TEXT2="#E6DCC8", TEXT3="#ABA3BC",
    BLUE="#8E61F7", BLUE_DIM="#6B3FD4", ON_ACCENT="#FFFFFF", SEL_BG="#3A2C6E",
    GREEN_TEXT="#6EE7A8", GREEN_BG="#0E3A26", GREEN_DIM="#0E3A26",
    RED_TEXT="#FDA4AF", RED_BG="#4A1020", RED_DIM="#4A1020",
    YELLOW_TEXT="#F7CB6B", YELLOW_BG="#3D2C0A", YELLOW_DIM="#3D2C0A",
    GOLD="#F2B441", GOLD_BG="#3A2A0A", SKY="#C4A8FF", SKY_BG="#2E2358",
    ACCENT2="#F2B441", ACCENT2_HOVER="#F7C96B", ON_ACCENT2="#1E1A2B",   # botón dorado
    CUT_RELEVANT="#12281F", CUT_REDUNDANT="#30121C", CUT_CONTEXTUAL="#2E230B",
    DROP_HOVER="#2A2148", SCROLL="#5C5479", DISABLED_BG="#262138", DISABLED_FG="#8A8399",
    CANCEL_BG="#4A1020", CANCEL_HOVER="#6B1730",
    # forma de onda
    CLS_RELEVANT="#34D399", CLS_REDUNDANT="#FB7185", CLS_CONTEXTUAL="#F2B441",
    CLS_PENDING="#9B6BFF", CUT_WAVE="#4C4566",
    WAVE_SEL="#2E2556", PLAYHEAD="#F2E3C6", HOVER_LINE="#ABA3BC", SEG_LINE="#40395C",
    GOLD_BAND="#F2B441", SKIP_BAND="#FB7185", START_LINE="#C4A8FF",
    BADGES={
        "claude_cli": ("#F5B39A", "#3B1A10"), "anthropic_api": ("#F5B39A", "#3B1A10"),
        "openai_api": ("#6EE7B7", "#022C22"), "gemini_api": ("#A5B4FC", "#1E1B4B"),
        "cloud": ("#93C5FD", "#172554"), "lm_studio": ("#FDBA74", "#431407"),
        "bedrock": ("#FCD34D", "#3F2D08"), "local": ("#6EE7A8", "#0E3A26"),
    },
)

LIGHT = dict(
    NAME="light",
    BG="#F6EFE2", PANEL="#FFFCF6", PANEL2="#F0E6D3", BORDER="#DCCEB3",
    TEXT="#1E1A2B", TEXT2="#3A3350", TEXT3="#635B78",
    BLUE="#6B3FD4", BLUE_DIM="#5B2FB8", ON_ACCENT="#FFFFFF", SEL_BG="#E4D8FF",
    GREEN_TEXT="#0F6B3B", GREEN_BG="#DDF5E3", GREEN_DIM="#DDF5E3",
    RED_TEXT="#A3122F", RED_BG="#FFE1E4", RED_DIM="#FFE1E4",
    YELLOW_TEXT="#7E4A00", YELLOW_BG="#FBE7B8", YELLOW_DIM="#FBE7B8",
    GOLD="#8F5600", GOLD_BG="#FBE7B8", SKY="#5B2FB8", SKY_BG="#EBE2FF",
    ACCENT2="#F2B441", ACCENT2_HOVER="#E5A32A", ON_ACCENT2="#1E1A2B",
    CUT_RELEVANT="#EEF6EC", CUT_REDUNDANT="#FBEEEC", CUT_CONTEXTUAL="#FBF3DF",
    DROP_HOVER="#EFE7FF", SCROLL="#BFB093", DISABLED_BG="#E9DFCC", DISABLED_FG="#857D90",
    CANCEL_BG="#FFE1E4", CANCEL_HOVER="#FECDD3",
    CLS_RELEVANT="#16A34A", CLS_REDUNDANT="#E11D48", CLS_CONTEXTUAL="#D9911A",
    CLS_PENDING="#6B3FD4", CUT_WAVE="#C7BBA3",
    WAVE_SEL="#E9DEFF", PLAYHEAD="#1E1A2B", HOVER_LINE="#635B78", SEG_LINE="#D5C8AD",
    GOLD_BAND="#E39A12", SKIP_BAND="#F43F5E", START_LINE="#6B3FD4",
    BADGES={
        "claude_cli": ("#9A3412", "#FFEDD5"), "anthropic_api": ("#9A3412", "#FFEDD5"),
        "openai_api": ("#047857", "#D1FAE5"), "gemini_api": ("#4338CA", "#E0E7FF"),
        "cloud": ("#1D4ED8", "#DBEAFE"), "lm_studio": ("#C2410C", "#FFEDD5"),
        "bedrock": ("#92400E", "#FEF3C7"), "local": ("#0F6B3B", "#DCFCE7"),
    },
)

THEMES = {"dark": DARK, "light": LIGHT}
