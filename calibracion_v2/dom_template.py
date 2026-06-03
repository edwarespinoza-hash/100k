# Plantilla estructural base para Tinbet (Fútbol)
# Estos selectores son el "esqueleto" que la automatización usará para navegar el DOM.
# Serán afinados según las capturas del Inspector que envíes por el chat.

DOM_TEMPLATE = {
    # El contenedor que engloba a todo un mercado
    # Basado en la captura: div class="eventpage_fe_Markets_expanded"
    "padre": {
        "selector": "div.eventpage_fe_Markets_expanded",
        "desc": "Contenedor principal de cada mercado."
    },
    
    # El elemento dentro del padre que contiene el nombre exacto del mercado
    # (Usado en V1, lo mantendremos como punto de partida)
    "titulo": {
        "selector": "h3.eventpage_fe_Markets_marketName", 
        "desc": "Sub-elemento con el nombre del mercado."
    },
    
    # El elemento que se debe hacer click si el mercado está colapsado para abrirlo
    "boton_desplegar": {
        "selector": "div.eventpage_fe_Markets_marketHeader",
        "desc": "Zona donde se hace clic para expandir/colapsar."
    },
    
    # La clase genérica de los botones de cuotas dentro del contenedor
    "boton_cuota": {
        "selector": "button.eventpage_fe_Selection_price", # Ajustar si es diferente en tu DOM
        "desc": "Elementos interactivos que representan las cuotas."
    }
}
