# Manual de Técnicas DOM (Calibración V2)

Este archivo sirve como **memoria a largo plazo** para la Inteligencia Artificial. Describe el objetivo y funcionamiento exacto de cada botón de prueba (Técnica) de la Sección 1 de la interfaz de calibración.

Al cambiar de Casa de Apuestas, la IA debe leer obligatoriamente este manual para saber *qué* se espera que haga la nueva casa a nivel estructural, basándose en las reglas aquí definidas. Se irá corrigiendo y aumentando en base a prueba y error.

---

## Sección 0: Reglas de Conexión y Prevención de EPIPE (Playwright & CDP)

Durante el análisis del DOM, la IA utiliza un doble enfoque para conectarse a las casas de apuestas que corren bajo SunBrowser: primero escanea los puertos por HTTP (`requests`) y luego ancla Playwright por WebSocket (`connect_over_cdp`). Para evitar que el motor de Chromium colapse y se genere un error fatal `EPIPE: broken pipe` que mate el servidor, **siempre se deben seguir estas dos reglas en el código Python de cada nueva casa:**

1. **Cierre Forzado del Socket HTTP:** Cualquier llamada a la API de debug del navegador (ej. `requests.get(f'http://127.0.0.1:{port}/json')`) **debe** incluir obligatoriamente la cabecera `headers={'Connection': 'close'}`. Esto evita que Python deje la conexión `Keep-Alive` viva, la cual chocaría con el WebSocket entrante de Playwright.
2. **Pausa de Oxigenación (Time Sleep):** Inmediatamente después de haber hallado el puerto correcto y antes de ejecutar `p.chromium.connect_over_cdp(...)`, se debe incluir un `time.sleep(0.5)`. Esto otorga a SunBrowser el margen necesario para limpiar el socket liberado y estar preparado para el túnel CDP.

---

## Técnica 1: Probar Padres

**Objetivo:** 
Aprender a identificar las secciones principales (contenedores HTML) donde se encuentran los distintos mercados de apuestas en la web.

**Procedimiento de Identificación (Rol de la IA):**
- La calibración se apoyará en una imagen de captura (enviada por el usuario en el chat) donde se muestra un ejemplo claro de un mercado.
- A partir de esa imagen, la IA debe inspeccionar el DOM y deducir la regla para identificar **todos los mercados existentes** de ese tipo.
- **Regla Estructural Base:** Todos los padres (mercados) están envueltos por un contenedor maestro (Padre mayor). La estrategia técnica será definir el "Padre" (contenedor maestro) y luego iterar para obtener sus "Subpadres" (cada uno de los contenedores de mercados individuales).

**Procedimiento de Verificación (Al dar clic en el botón "Probar Padres"):**
- Cuando se presione el botón en la interfaz, se ejecutará la rutina de búsqueda para la casa actual.
- El servidor levantará Playwright, se anclará a la pestaña principal (usando `http://127.0.0.1:puerto/json`), ubicará el/los contenedores padres y retornará una respuesta que la interfaz interpretará.
- Si Playwright encuentra correctamente al menos un contenedor padre con la estructura esperada, marcará el semáforo como verde. En caso contrario, el semáforo quedará rojo y mostrará el error devuelto por la IA o por el motor de Playwright.

**Regla de Arquitectura de Código:**
- Toda la lógica (scripts, selectores, funciones) de este paso irá **exclusivamente dentro de la carpeta de la casa correspondiente** (ej. `calibracion_v2/tinbet/`).
- Cada casa tendrá sus propios botones/scripts de prueba en su interior.
- Si en la interfaz se selecciona otra casa, el sistema central (`servidor_v2.py`) debe ir a buscar la función/script respectivo dentro de la subcarpeta de esa nueva casa, sin mezclar código general.

---

## Técnica 2: Probar Títulos

**Objetivo:**
Extraer y listar todos los nombres (títulos) de los mercados de apuestas que están cargados en el DOM (dentro de los Subpadres detectados en la Técnica 1). Esto permite al usuario seleccionar dinámicamente sobre qué mercado quiere realizar las pruebas de las técnicas 3 (Despliegue) y 4 (Cuotas).

**Procedimiento de Identificación (Rol de la IA):**
- La calibración se apoyará en una imagen enviada por el usuario, que mostrará el elemento HTML específico (típicamente un `<span>`, `<div>` o encabezado) que contiene el texto del título, *dentro* del contenedor del Subpadre.
- La IA debe deducir el selector exacto para encontrar ese título **dentro de cada Subpadre** (por ejemplo: `subpadre.querySelector('.clase_titulo')`).

**Procedimiento de Verificación (Al dar clic en el botón "2. Probar Títulos"):**
- El script debe recorrer todos los Subpadres visibles encontrados, extraer el texto de su título, y enviar esta lista limpia y sin duplicados al frontend.
- La interfaz tomará esa lista y poblará automáticamente los menús desplegables (comboboxes) asociados a los botones "3. Probar Despliegue" y "4. Probar Cuotas".

---

## Técnica 3: Probar Despliegue

**Objetivo:**
Centrar visualmente el mercado seleccionado y garantizar que sus cuotas internas estén desplegadas/activadas, interactuando con la página físicamente mediante el hardware Arduino de forma segura.

**Reglas de Flujo y Seguridad (Uso del Cuadro de Visión):**
1. **Fijar Objetivo:** Leer qué título de mercado seleccionó el usuario en el combobox.
2. **Scroll Inteligente:** Si el mercado no está dentro del área visible dictada por el `cuadro_vision.json` (capturado en la Sección 0):
   - La IA debe elegir **una sola vez** uno de los 5 *puntos de desplazamiento* pregrabados y posicionar el cursor ahí.
   - Aplicar la rueda de scroll progresivamente hasta que **el inicio (cabecera)** del contenedor del mercado ingrese dentro de la zona Y segura del `cuadro_vision.json` (solo hace falta validar el `y` de inicio).
3. **Validación de Zonas antes del Clic:**
   - Hay una regla estricta universal: **Antes de dar cualquier clic**, se debe verificar matemáticamente que las coordenadas `Y` del objetivo caen *dentro* del rango Y definido por los 2 puntos del `cuadro_vision.json`. Si cae fuera o pisando la cabecera (fuera del cuadro de visión), se debe seguir escroleando.
4. **Despliegue Dinámico (Aislamiento y Expansión Robusta):**
   - Una vez centrado en zona segura, la IA debe determinar si el mercado está expandido o colapsado. **Jamás se debe deducir este estado preguntándole a un "contenedor padre mayor"**, porque si ese contenedor agrupa varios mercados, Javascript podría leer por error el estado del mercado vecino.
   - **Lectura del Estado:** Siempre se debe partir del nodo exacto del Título (`H3`) y preguntar *sólo a su padre más cercano* usando `targetH3.closest('[aria-expanded]')`. Si esto falla, buscar un hermano del H3, pero nunca subir hasta los contenedores globales (como `sideMarkets` o `container`).
   - **Resolución de Títulos Dinámicos (OBLIGATORIO):** Jamás asumas, inventes o hardcodees lógicamente el título de un mercado de apuestas. Cada casa nombra los mercados distinto. Peor aún, muchos títulos son **dinámicos** e involucran el nombre literal de un equipo (ej. `Vasco da Gama: Total de Goles Más/Menos`). Siempre debes usar JavaScript (CDP/Playwright) para extraer el marcador y nombres de equipos (`.eventpage_fe_LiveScoreboard_eventInfoBlock`) y luego concatenarlos (ej. `team1 + ": Total de Goles Más/Menos"`) para buscar el H3 exacto. Para comparar strings en el DOM, siempre normaliza quitando tildes y pasando a minúsculas (`normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()`) para evitar errores por variaciones de encoding como `Más/Menos` vs `Mas/Menos`.
   - **Acción de Clic de Expansión:** Si el elemento indica `aria-expanded="false"`, significa que está colapsado. La acción de clic físico de Arduino debe dirigirse **estrictamente a las coordenadas centrales del texto del Título (H3)** (`targetH3.getBoundingClientRect()`), ya que es el blanco más grande, seguro e invariable para abrir un mercado.
   - **Búsqueda de Botones Internos (Ej. Sliders):** Si hay que buscar botones secundarios dentro del mercado, primero se debe "aislar" el DOM del mercado individual. Para ello, se escala desde el H3 hacia arriba pero colocando un "techo" estricto (ej. detener el `while` si se toca `eventpage_fe_Markets_sideMarkets`). Esto evita que un `querySelector` robe un botón de otro mercado hermano.

---

## Técnica 4: Probar Cuotas

**Objetivo:**
Garantizar la identificación y trazabilidad de todos los botones de cuotas (selecciones) dentro de un mercado específico, recorriéndolos físicamente con el mouse de forma segura.

**Reglas de Flujo y Seguridad:**
1. **Preparación Previa Obligatoria:** Esta técnica hereda automáticamente toda la rutina de la Técnica 3. **IMPORTANTE:** El botón "4. Probar Cuotas" cuenta con su *propio combobox* en la interfaz, por lo tanto, la IA debe leer el mercado objetivo desde ese selector específico. Antes de escanear cuotas, el sistema debe ubicar dicho mercado, validar su posición `Y` en la zona segura, expandir el contenedor (si estaba colapsado) dando clic al Título, y activar la vista de lista (ej. botón Sliders).
2. **Identificación Localizada de Cuotas:** Usando una captura de pantalla de referencia provista por el usuario, la IA deducirá el selector exacto de los botones de cuotas. La búsqueda debe ejecutarse **exclusivamente dentro del DOM aislado** del mercado actual para evitar extraer cuotas de otros mercados vecinos.
3. **Validación Dinámica y Scroll por Cuota (OBLIGATORIO):** Jamás se debe asumir que, porque el Título del Mercado está visible, las cuotas de abajo lo estarán. Especialmente en resoluciones pequeñas o con cuotas que están al final de una lista larga (ej. Doble Oportunidad, Marcador Exacto), los botones pueden quedar por debajo del cuadro físico de visión.
   - **Regla Estricta:** Si tras evaluar la cuota con JS se detecta que su coordenada `Y` escapa del cuadro seguro (`y_min_seguro` y `y_max_seguro`), **NO SE DEBE ARROJAR ERROR NI ABORTAR**. 
   - **Corrección Autónoma:** El script debe mover el ratón autónomamente hacia un "punto de desplazamiento seguro", iniciar un bucle `while` idéntico al de los Padres, aplicar `mouse._send_raw_cmd("SW, ...")` dinámico y re-evaluar la posición del botón de cuota con JS hasta que éste ingrese de lleno en el área segura de visión.
   - **Desplazamiento Físico y Clic:** Únicamente cuando la cuota está en zona segura confirmada (o no fue necesario hacer scroll), se enviará la orden de movimiento físico (coordenadas lógicas enviadas al Arduino) hacia el centro geométrico del botón de la cuota con su respectivo padding aleatorio.
4. **Prohibición de Clics (Sólo para Tests):** Por motivos de seguridad durante la calibración de la Sección 1, no se efectuará clic en las cuotas. Sin embargo, en los scripts finales del Laboratorio (`_cuota.py`), **SÍ se efectúa el clic (`click=True`)** como paso culminante.

---

## Sección 2: Extraer Marcador y Equipos

**Objetivo:**
Capturar en tiempo real el nombre de los equipos contendientes y el marcador (score) actual del evento desde la zona superior del Sportsbook (dentro del Iframe o la página principal), antes de proceder a la exploración de los mercados.

**Procedimiento de Identificación (Rol de la IA):**
- La calibración se apoyará en una imagen enviada por el usuario, mostrando la cabecera o bloque (padre) que contiene los elementos hijos con los nombres de los equipos y el marcador.
- La IA deducirá el selector exacto para extraer el texto de estos nodos específicos y los devolverá estructurados al backend.

**Procedimiento de Verificación (Al dar clic en el botón "Capturar Marcador"):**
- El script localizará el contenedor en el DOM, extraerá los strings correspondientes a los equipos (ej. "Local vs Visitante") y sus puntuaciones.
- La información capturada será enviada al frontend y mostrada en un panel especial dedicado exclusivamente al marcador (Scoreboard).

**Regla de Arquitectura:**
    - Al igual que las Técnicas DOM de la Sección 1, el script (generador) para extraer el marcador no debe estar en el código global, sino alojado directamente dentro de la carpeta correspondiente a la casa de apuestas (ej. `tinbet/tecnicas.py`), garantizando que la lógica específica de parseo no contamine otras casas.

---

## Sección 3: Laboratorio de Mercados y Estructura de Entregables

**Objetivo:**
Crear un entorno visual e interactivo (Grid de Mercados) que permita visualizar todos los mercados que envía el escáner y saber en tiempo real cuáles ya tienen reglas construidas (color verde) y cuáles faltan mapear (color plomo).

**Procedimiento de Estudio Dinámico (Prompt-Driven):**
El mapeo no se hará de golpe a ciegas, sino que se guiará de forma conversacional a través del chat con la IA. 

> [!WARNING]
> **REGLA DE ORO DE REUTILIZACIÓN ESTRUCTURAL:** La IA **JAMÁS** debe crear scripts desde cero para buscar el navegador, lidiar con los puertos (CDP), encontrar iframes, o extraer el marcador y títulos. **Todos estos problemas técnicos YA FUERON RESUELTOS** en las Técnicas de la Sección 1 y 2 (ubicadas en `tecnicas.py`). Para investigar un nuevo mercado, la IA está **obligada** a importar y reutilizar las funciones testeadas (como `obtener_puertos_activos()`, la extracción del frame correcto y los selectores anti-colapso) que ya funcionan a la perfección. No reinventar la rueda.

1. **La Petición:** El operador (usuario) solicita en el chat: *"Desarróllame la regla para el mercado X (ej. `Team1 Win`)"*.
2. **Control Físico y Despliegue (Intervención de la IA):** Para poder estudiar el DOM, la IA debe tomar el control del Arduino. Ubicará la ventana del navegador CDP (usando `obtener_puertos_activos()`), y utilizará la *Técnica 3* para hacer scroll físico, ubicar el título potencial y **darle clic para desplegarlo**. Todo esto frente a los ojos del usuario.
3. **Búsqueda Contextual e Inteligencia de Títulos:** La IA lista los títulos del DOM y deduce cuál corresponde al mercado. Al hacer esto, debe estudiar si el título del DOM es **Estático** o **Dinámico**:
   - **Títulos Estáticos:** Si la sección se llama igual sin importar quién juegue (ej. `Resultado del Partido (1X2)`), la IA extrae el string *literal y exacto* de la web y lo guarda en la regla para hacer una búsqueda literal. Jamás debe inventar palabras clave.
   - **Títulos Dinámicos:** Si el título involucra el nombre de un equipo (ej. `Alianza Lima: Total de Goles`), la IA identifica la variable (`Team 1`) y la parte estática (`: Total de Goles`). En la regla final, buscará la parte estática de forma literal y cruzará la parte variable usando **puntajes (Fuzzy Matching)** contra los nombres del marcador.
4. **Análisis Estructural (Cuotas):** Con la sección ya desplegada, la IA analiza los botones dentro del contenedor. Si los botones son dinámicos (nombres de equipos), se aplica Fuzzy Matching.
5. **Generación de Código (Flujo Paso a Paso):** A diferencia de configuraciones JSON, la IA generará **código Python real** que controlará al hardware en la carpeta `tinbet/futbol/paso_intermedio/`. 
   **REGLA DE CREACIÓN:** El proceso de creación es estrictamente secuencial y por petición. La IA **NUNCA** creará ambos scripts (`_padre` y `_cuota`) simultáneamente.
   - Si el usuario pide crear el "Padre", la IA creará **únicamente** `[mercado]_padre.py`. Luego, se detendrá y esperará a que el usuario verifique en la UI que el ratón escrollea y despliega el acordeón correctamente.
   - Solo cuando el usuario confirme el éxito y solicite expresamente la regla de la cuota, la IA procederá a crear `[mercado]_cuota.py`.

### 1. Las "Reglas Padre" (`mercado_padre.py`)
**Misión Estricta:** Replicar EXACTAMENTE la funcionalidad y el código del "Botón 3" (Despliegue) de la Sección 1.
Para evitar problemas de reseteo del puerto serial del Arduino por abrir/cerrar múltiples veces la comunicación en helpers abstraídos, la Regla Padre debe ser un **Copy-Paste adaptado** de la función `probar_despliegue_stream()` ubicada en `tecnicas.py`.
- Debes inicializar una única instancia de `ArduinoMouse()` al principio del script.
- Debes aplicar la misma búsqueda y validación de Fuzzy Matching (de la V1 o tu lógica de recolección previa).
- Mantener la misma lógica de `js_find_market`, scroll, y el `click_logical()` inyectado. 
  **OBLIGATORIO:** En el bucle de scroll (`SW`), no uses cadencia estática (`SW,-1`). Debes calcular la distancia y lanzar un scroll más agresivo (`SW, -3` o `-4`) si estás lejos, reduciendo a 1 si estás cerca. Las pausas entre scroll deben ser de `time.sleep(random.uniform(0.15, 0.35))`.
  **OBLIGATORIO:** Inmediatamente después del comando de movimiento a la zona segura de desplazamiento (`M`), debes usar una pausa humana corta y aleatoria `time.sleep(random.uniform(0.03, 0.1))` antes de empezar a girar el scroll. Está totalmente prohibido usar pausas estáticas largas y robóticas como `time.sleep(0.5)`.
  **OBLIGATORIO:** En el JS que devuelve las coordenadas a cliquear, no devuelvas el centro absoluto (`r.x + r.width/2`). Aplica un Padding del 20% interno y calcula un punto `Math.random()` dentro de esa área segura para evitar que el bot dé clics robóticos en el mismo pixel exacto.
- Reemplazar todos los `yield` por `print()`.
- **PROHIBICIÓN ESTRICTA:** No usar emojis ni caracteres Unicode como `✓`, `⚠`, o `ℹ` en los prints, porque el subprocess de Windows (cp1252) explotará con un `UnicodeEncodeError` y cancelará los clicks. Usa `OK|`, `WARN|`, `INFO|` en su lugar.
- Usar tu lógica particular para buscar el contenedor (ej. `Resultado del Partido (1X2)`).

### 2. Las "Reglas de Cuota" (`mercado_cuota.py`)
Un programa completo que busca el título, entra al contenedor, encuentra el botón correcto de la cuota y hace clic en él (aplicando el padding anti-bot del 20%).

**Procedimiento Oficial para crear una Regla de Cuota:**
1. **Continuación del Padre:** La regla de cuota jamás se escribe desde cero ni reinventa el inicio. Es una copia exacta del script `_padre.py` ya aprobado, al cual se le añade al final la lógica para encontrar y cliquear la cuota.
2. **Estudio Obligatorio del Padre en Vivo:** Antes de intentar codificar la búsqueda de la cuota, la IA **debe ejecutar por sí misma** (vía consola) el script `_padre.py` correspondiente. Esto forzará al Arduino a escrolear y dejar el mercado perfectamente desplegado y centrado en el DOM real.
3. **Análisis de Hijos (Botones de Cuota):** Una vez que el mercado esté desplegado físicamente, la IA usará un script explorador para leer todos los botones hijos dentro de esa sección (basándose en cómo lo hace el Botón 4 de la Sección 1).
4. **Deducción Inteligente de la Regla:** Al examinar los textos de los botones, la IA definirá la lógica para encontrar el botón correcto basado en la variable `(N)` o en el equipo requerido. Si los botones contienen textos dinámicos de equipos, aplicará Fuzzy Matching.
5. **Ejecución del Clic (C/MC):** Finalmente, al ubicar el botón correcto, aplicará el cálculo de coordenadas con el padding reducido (anti-bot) explicado anteriormente, y lanzará el comando físico para hacer click en la cuota.

**Regla de Acoplamiento (Interfaz UI vs Script):**
Los botones del Laboratorio (los cuadraditos) deben estar vivos. Cuando el operador da clic en un botón de mercado en la UI (ej. "Team1 Win"), el frontend debe enviar una petición al backend para que este ejecute inmediatamente el programa `[mercado]_padre.py` asociado a ese deporte y casa, validando su funcionamiento físico en tiempo real. Además, el backend debe leer si existen estos archivos Python para cambiar el color del botón (Plomo = Vacío, Amarillo = Paso intermedio, Verde = Regla final).

**Autonomía de la Regla:** Cada programa en `paso_intermedio` o `reglas_finales` debe ser autónomo (importando las herramientas de `tecnicas.py`) y ejecutar el movimiento físico del ratón de principio a fin para ese mercado específico.

### Reglas Críticas (Aprendizajes de Errores Graves)
Para evitar corromper la funcionalidad previamente validada por el usuario, la IA debe adherirse a estas directrices estrictas al momento de programar o modificar reglas:

1. **Nunca Asumir ni Inventar Títulos:** Jamás adivines cómo se llama un mercado en una casa de apuestas (ej. asumir "Total de Goles" o "Corners" sin validarlo). Si un título no está confirmado o mapeado visualmente, **primero se debe ejecutar una técnica de extracción (como la Técnica 2 o un script explorador)** para leer literalmente lo que devuelve el DOM de la página. Sólo con la evidencia del DOM en mano, se procede a relacionar el título al mercado.

2. **Respetar la Lógica Estricta Aprobada:** Si una rutina de búsqueda (como el `===` estricto del Botón 3) ya fue probada y confirmada como exitosa por el usuario, **está terminantemente prohibido modificarla** inyectando algoritmos de normalización de Unicode, supresión de tildes o variables complejas no solicitadas. La IA no debe "reinventar la rueda" intentando prever fallos imaginarios, ya que esto suele romper la arquitectura base probada.

3. **No Eliminar Elementos de la Interfaz (Frontend):** Cuando el usuario pide "eliminar una regla" para un mercado que aún no se puede mapear, **solamente se debe borrar la Regla Padre (el archivo físico `.py`) y su entrada en el generador**. Jamás se debe borrar el mercado del archivo de configuración de la UI (ej. `mercados_importantes.json`), ya que el usuario necesita seguir viendo el botón en la interfaz, el cual se tornará color "plomo" indicando automáticamente que está huérfano de lógica.

4. **Sincronización Exacta de Nombres de Archivo:** Los scripts intermedios deben ser generados con el nombre exacto que el servidor frontend espera. Si el frontend limpia `TO(N)` a `to_n`, el archivo debe ser `to_n_padre.py`. Un guion bajo extra por un mal reemplazo de strings (ej. `to_n__padre.py`) causará que el servidor no encuentre el script y aborte con un "Error de red", ejecutando reglas fantasma de la papelera si existen.

5. **Peligro de Inyección de Javascript en Python (Errores de Regex):** Cuando se inyectan strings multilínea de Javascript (`js_find_market = """..."""`) dentro del código Python, se debe tener cuidado extremo con los escapes. Expresiones Regulares en JS como `/.replace(/\n/g, ' ')/` se corromperán al pasar por el evaluador de Python y Playwright lanzará un error fatal `SyntaxError: Invalid regular expression: missing /`. **Regla obligatoria:** Evitar usar Regex crudo en el JS inyectado. En su lugar, usa métodos puramente nativos de cadenas como `texto.split(String.fromCharCode(10)).join(' ')` asegurándote de no usar barras invertidas riesgosas.

6. **Bloqueos Temporales Excesivos (Anti-Bot dinámico):** Al ejecutar el comando de clic físico `mouse._send_raw_cmd("C")`, bajo **ninguna** circunstancia se deben usar pausas largas o estáticas como `time.sleep(0.8)`. Esto ralentiza la operación global inaceptablemente. **Regla obligatoria:** Utiliza pausas dinámicas extremadamente cortas en milisegundos (`time.sleep(random.uniform(0.05, 0.15))` antes de hacer clic, y `time.sleep(random.uniform(0.1, 0.2))` inmediatamente después). Esto garantiza fluidez sin levantar sospechas.

7. **Evitar Scroll Innecesario (Optimización de Velocidad):** Antes de mover el ratón al "punto de desplazamiento seguro" e iniciar el bucle de scroll (`mouse._send_raw_cmd("SW, ...")`), es **obligatorio** validar primero si el mercado ya se encuentra visible en la zona segura (`y_min_seguro <= y <= y_max_seguro`). Si el mercado ya está a la vista, se debe omitir por completo el movimiento hacia el punto de desplazamiento y el bucle de scroll. Mover el ratón inútilmente delata que el script no tiene conciencia visual.

8. **Jamás Asumir Textos de Botones de Cuotas (Uso Obligatorio de Técnica 4):** Así como no se deben adivinar los títulos de los mercados, **ESTÁ TERMINANTEMENTE PROHIBIDO adivinar o asumir los textos internos (nombres) de los botones de cuotas** (ej. asumir que dirán "1x", "x2", "12"). Las casas de apuestas frecuentemente usan combinaciones extrañas (ej. "Local/Empate", etc.). Antes de programar cualquier regla `_cuota.py`, la IA está **OBLIGADA** a estudiar la estructura real de los botones de ese mercado ejecutando la Técnica 4 (Probar Cuotas) en la UI (o su equivalente lógico `probar_cuotas_stream`) para leer literalmente cómo la casa llama a esos botones en el DOM y adaptar el algoritmo de extracción `js_find_quota_button` en base a evidencias sólidas extraídas en tiempo real.

9. **Estudio Obligatorio en Vivo (Usando al Padre):** Antes de programar la lógica final de la cuota, debes desplegar la sección del mercado físicamente en la interfaz **usando al script Padre correspondiente**. Jamás intentes crear una regla final a ciegas sin haber lanzado al Padre para estudiar cómo renderizan los botones en la pantalla real.

10. **Prohibido Tocar al Padre (Arquitectura Inmutable):** Cuando estés elaborando o corrigiendo la regla final (la Cuota), te queda **ESTRICTAMENTE PROHIBIDO** modificar o reescribir el script Padre (`_padre.py`). El Padre es únicamente tu vehículo y referencia para abrir la puerta; una vez validado, se vuelve intocable. Todos los desarrollos de selección y clicks de botones deben ocurrir única y exclusivamente en el archivo de la cuota (`_cuota.py`).

### API de Hardware: Motor Físico (REGLA DE ORO)
**Bajo ninguna circunstancia** un script de regla de mercado (ni `_padre.py` ni `_cuota.py`) debe importar la librería Arduino ni calcular distancias, padding, offsets o cuadros de visión de manera estática. Todo el motor físico de la Sección 0 y Sección 1 ya está calibrado.

Para interactuar físicamente, el script individual **sólo** debe encontrar el elemento HTML (Playwright Handle) y delegar la acción a la función universal en el core:
```python
from tinbet.tecnicas import mover_mouse_fisico_a_elemento

# El script individual sólo busca el handle en el DOM y llama a la función:
mover_mouse_fisico_a_elemento(page, target_frame, element_handle, descentralizado=True, click=False)
```
Esta función maestra internamente hace:
1. Extrae los Offsets y el DPI.
2. Comprueba si el elemento está en la zona del `cuadro_vision.json`.
3. Si no lo está, hace `mouse.wheel` físico hasta centrarlo.
4. Calcula el padding anti-bot seguro (si `descentralizado=True`).
5. Dispara la orden al `ArduinoMouse`.

---

## Sección 4: Pruebas de Calibración
Una vez que las reglas han sido pasadas a `reglas_finales/`, se utilizará la Sección 4 en la UI para simular el comportamiento del bot en producción. Consistirá en un simple campo de texto (Input) y un botón de "Probar Mercado". Al ingresar un string de escáner puro (ej: `AH1(+1.5)`) y dar clic en probar, el bot debe ejecutar el proceso completo: buscar la regla autónoma, deducir la variable, hacer el scroll humano y extraer la cuota correcta.

---

## Regla de Lectura del DOM (Navegando el Código Oculto)

**El Problema de los Iframes y Shadow DOMs:**
During la exploración con la sonda de detección, se confirmó que varias casas de apuestas (como Tinbet) no renderizan sus cuotas y mercados en el documento principal (`page`). En su lugar, incrustan el Sportsbook completo dentro de un **Iframe sin nombre (o con URL vacía)**. Si el script intenta buscar con un `page.locator()` o `page.query_selector()`, fallará indicando que el mercado no existe.

**Estrategia de Solución Obligatoria:**
1. **No asumir que todo está en `page`**: Al conectarse por CDP (Playwright), la IA siempre debe listar e iterar a través de todos los frames (`page.frames`).
2. **Identificación por Contenido**: Para encontrar el frame correcto que tiene los mercados, la IA debe buscar dentro de los iframes palabras clave o clases específicas de la casa (ej. `eventpage_fe_markets_expanded` para Tinbet).
3. **Ejecución Localizada**: Una vez hallado el frame objetivo (`target_frame`), todas las búsquedas del DOM (`query_selector`, bounding boxes) deben hacerse estrictamente sobre la variable de ese frame, no sobre la página entera.
4. **Búsqueda Topológica Inversa (Anti-Colapso)**: En las casas de apuestas, a menudo los mercados colapsados cambian su nombre de clase (por ejemplo, pierden la clase `_expanded`). Para que la IA detecte **todos** los elementos sin importar su estado, nunca debe iterar usando clases como `expanded`. En su lugar, debe buscar siempre los Títulos (`H3` o similares) y a partir de ellos escalar en reversa en el árbol DOM usando Javascript (`parentElement` o `closest`) para deducir cuál es el contenedor de mercado padre real.

---

## Reglas Físicas de Hardware y Anti-Bot (Arduino Mouse)

**Reglas Operativas de Seguridad (Arduino Mega):**
- **Deltas Relativos Obligatorios:** El comando `M` del firmware V7.1 *siempre* espera recibir la diferencia a recorrer (`dx, dy`) desde la posición en la que se encuentra el cursor en ese milisegundo. **Jamás se deben enviar las coordenadas absolutas de la pantalla** (`M, X, Y`), de lo contrario el ratón ejecutará un salto gigantesco y descalibrará todas las matemáticas relativas posteriores.
- **Lazo Cerrado de Verificación (OBLIGATORIO):** Jamás asumas que el ratón llegó perfectamente a su destino (puede chocar con bordes o descalibrarse). Todo movimiento del ratón DEBE estar envuelto en un bucle (`while intentos < 5`) que lea la posición física real con `user32.GetCursorPos()`, calcule el error físico (`abs(pt.x - target_fis_x) <= 5` y lo mismo en Y), y si no está dentro de este margen de +-5px, re-calcule el delta relativo (`dx, dy`) desde la nueva posición y vuelva a enviar el comando `M`. Si tras 5 intentos no logra aterrizar, debe abortar y marcar error.

**Tácticas Anti-Detección (Obligatorias):**
- **Scroll Humanizado:** Al utilizar la rueda del ratón (`SW`) para bajar hacia un mercado, **jamás se debe usar una velocidad o cadencia constante** (ni bajar la misma cantidad de píxeles estáticos de forma rítmica). La IA debe calcular cuánto falta para llegar y bajar de forma aleatoria/agresiva si está lejos, y suavizar si está cerca, simulando a un humano buscando un texto.
- **Clic Descentralizado (Padding del 20%):** Los bots suelen traicionar su naturaleza al dar clic matemáticamente en el centro exacto de un botón o contenedor (50% X, 50% Y). Para evitarlo, la IA debe reducir imaginariamente el tamaño del botón en un 20% (crear un "padding" interno de seguridad) y apuntar a un punto **aleatorio** dentro de ese rectángulo reducido. Jamás ir directo al centro geométrico.

**El factor de escala de Windows (ej. 1.25x o 125%):**
- **Para los "Puntos de Desplazamiento" (Sección 0):** Como estos son 5 puntos estáticos pregrabados de la pantalla física completa, los deltas (diferencia entre posición actual y destino) **SÍ se dividen por el factor de escala (dpi_scale)** antes de enviarse al Arduino. Esto asegura que el desplazamiento cuadre matemáticamente con el firmware del mouse.
- **Para los "Elementos del DOM" (Sección 1 en adelante):** Las secciones y mercados encontrados dinámicamente mediante DOM devuelven coordenadas "Lógicas". El ratón de Windows operado como HID *absorbe* automáticamente el escalado, por lo que se le deben enviar los "Píxeles Lógicos" a recorrer. La fórmula matemática estricta a utilizar es:
  `dx = int(round(destino_logico_x - (origen_fisico_x / dpi_scale)))`
  `dy = int(round(destino_logico_y - (origen_fisico_y / dpi_scale)))`
- **Regla Estricta:** El firmware de la placa Arduino **jamás debe ser modificado**. Además, en todos los tests visuales se debe agregar una lectura del `GetCursorPos()` post-movimiento para calcular y reportar la desviación del cursor a la interfaz.
- **Comando de Scroll (Rueda del Ratón):** La nomenclatura correcta para enviarle al Arduino la orden de girar la rueda del ratón es usando la instrucción `SW`.
  - `SW,1` (Scroll hacia arriba, hace que los elementos bajen en la pantalla).
  - `SW,-1` (Scroll hacia abajo, hace que los elementos suban en la pantalla).

### API y Comandos Soportados por el Firmware (Mega.h)
El microcontrolador Arduino Mega tiene un firmware de "Motor Biomimético V7.1" que interpreta los siguientes comandos enviados vía Serial (`_send_raw_cmd`):

- **Movimiento de Ratón (Relativo)**
  - `M,dx,dy`: Realiza un movimiento curvo biomimético hacia la coordenada lógica sin hacer clic.
  - `MC,dx,dy`: Realiza un movimiento curvo biomimético hacia la coordenada lógica y automáticamente efectúa un clic izquierdo al llegar, simulando un "asentamiento humano".
- **Clics y Scroll**
  - `C`: Efectúa un clic izquierdo en la posición actual con una duración humana aleatoria (entre 45ms y 95ms).
  - `SW,amount`: Ejecuta scroll de la rueda del ratón (rango válido de -10 a 10). `SW,-1` va hacia abajo, `SW,1` hacia arriba.
- **Teclado (Tipeo)**
  - `T,texto`: Escribe velozmente una cadena de texto emulando pulsaciones.
  - `K,ENTER`: Presiona la tecla especial Enter.
- **Configuraciones de Inercia y Pausas (Guardado en EEPROM)**
  - `S,factor`: Modifica el factor global de velocidad del ratón (0.2 a 4.0).
  - `P,poll`: Modifica los ms de polling rate del USB.
  - `CFG,fase,parametro,valor`: Permite sintonizar la inercia (G, W, V) en tiempo real para las 3 fases del movimiento, así como modificar la probabilidad de pausa (`P`) y duraciones de pausa (`PMIN`, `PMAX`). Estos valores quedan guardados en la memoria EEPROM permanentemente.

---

## Regla de Visibilidad y Cálculo Absoluto de Coordenadas

Al navegar Iframes y hacer scroll, la IA debe implementar dos validaciones obligatorias para evitar que el ratón salte a valores negativos irreales (ej. Y = -1240) o que cuente elementos ocultos:

1. **Filtrado Visual Obligatorio en JS:** Al obtener listas de contenedores (subpadres, botones), la inyección JS **debe filtrar** todo aquello que esté oculto o fuera del scroll superior. Solo se procesan elementos donde:
   `rect.width > 0 && rect.height > 0 && rect.y >= 0`
   
2. **Suma del Offset del Iframe:** `getBoundingClientRect()` devuelve la "Y" respecto al borde interno del iframe, no de la pantalla completa. Si la casa usa Iframes (ej. Tinbet), la IA **debe extraer la posición absoluta del Iframe** (`iframe_bbox['y']`) usando la API de Playwright (`frame.frame_element().bounding_box()`) y sumarla matemáticamente a la coordenada final del objetivo antes de enviárselo al hardware.

---

## Nomenclatura del Escáner (mercados_importantes)

El archivo `mercados_importantes.json` contiene los mercados homologados provenientes del escáner unificado. Para que el bot sea robusto e inteligente, no debe buscar strings rígidos literales, sino que debe interpretar la nomenclatura como una **Familia + Variable**. 

La letra `(N)` dentro del mercado **no es literal**, representa un número dinámico o parámetro variable (por ejemplo, la cantidad de goles, la línea de sets o el hándicap).

### Ejemplos de Familias y Variables

1. **1X2 (Resultado Final)**
   - `Team1 Win` o `1`: Gana el equipo local (Team 1).
   - `Team2 Win` o `2`: Gana el equipo visitante (Team 2).
   - `X`: Empate (Draw).

2. **Doble Oportunidad**
   - `1X`: Gana el equipo local o empatan.
   - `X2`: Gana el visitante o empatan.
   - `12`: Gana el local o gana el visitante.

3. **Total Over / Total Under (Más / Menos)**
   - `TO(N)`: Total Over. Más de `N` goles/puntos en el partido. Ej: `TO(2.5)`.
   - `TU(N)`: Total Under. Menos de `N` goles/puntos. Ej: `TU(1.5)`.
   - `TO(N) for Team1`: Total Over exclusivo del Equipo Local.
   - `TU(N) - Corners`: Menos de `N` Tiros de Esquina en total.
   - `TO(N) - Sets`: Más de `N` Sets jugados en el partido.
   - `TO(N) Yellow cards`: Más de `N` tarjetas amarillas.

4. **Hándicaps (Asiáticos y Europeos)**
   - `AH1(N)`: Hándicap Asiático para el local. Se le suma o resta `N` al marcador. Ej: `AH1(+1.5)` (el local empieza ganando por 1.5 goles) o `AH1(-0.5)` (al local se le resta 0.5 goles).
   - `AH2(N)`: Hándicap Asiático para el visitante.
   - `AH1(0,0)/DNB`: Draw No Bet (Apuesta sin empate) / Hándicap Asiático 0.
   - `EH1(N)`: Hándicap Europeo. A diferencia del asiático, maneja números enteros (Ej. `EH1(-1)`) y contempla el empate.

5. **Otros Mercados Especiales**
   - `Both to Score`: Ambos equipos marcan (Anotan los dos).
   - `One Scoreless`: Uno o ambos equipos no marcarán (Ambos anotan: No).
   - `Odd`: Total de puntos o goles es Impar.
   - `Even`: Total de puntos o goles es Par.

### La Filosofía de la Variable (N) en las Reglas
La regla que se guarde en `reglas_mercados.json` **jamás** debe atarse a un número específico. La regla de la familia `TO` debe indicarle a la IA: *"Abre el acordeón 'Total de Goles', busca la tabla de cuotas, ubica la fila que coincide con el valor de la variable `(N)` y extrae la celda de la columna 'Más'"*. De esta manera, una única regla autónoma es capaz de procesar `TO(0.5)`, `TO(5.5)` o `TO(12.5)`.
