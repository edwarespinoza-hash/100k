/**
 * Calibration Dashboard Controller
 * Handles UI interactions, events, and dynamic system logging.
 */

// Define allowed log levels
type LogType = 'info' | 'success' | 'warning' | 'error';

class CalibrationDashboard {
  // DOM References
  private selectCasa: HTMLSelectElement | null = null;
  private selectDeporte: HTMLSelectElement | null = null;
  private btnCapturarInicial: HTMLButtonElement | null = null;
  private btnTraerAlFrente: HTMLButtonElement | null = null;
  private inputLinkDirecto: HTMLInputElement | null = null;
  
  private lastDebugPort: string | null = null;
  
  private logsConsole: HTMLDivElement | null = null;
  private btnClearLogs: HTMLButtonElement | null = null;
  private btnCopyLogs: HTMLButtonElement | null = null;
  
  private btnCapturarDesplazamiento: HTMLButtonElement | null = null;
  private btnProbarStep1: HTMLButtonElement | null = null;
  private btnCapturarEsquina: HTMLButtonElement | null = null;
  
  private selectMercado: HTMLSelectElement | null = null;
  private selectSeccion: HTMLSelectElement | null = null;
  private btnEnlazarStep2: HTMLButtonElement | null = null;
  private btnProbarStep2: HTMLButtonElement | null = null;
  
  private inputPruebaDesplegar: HTMLInputElement | null = null;
  private btnProbarStep3: HTMLButtonElement | null = null;
  
  private inputPruebaFinal: HTMLInputElement | null = null;
  private btnProbarStep4: HTMLButtonElement | null = null;
  
  private btnCalibrarCasa: HTMLButtonElement | null = null;

  // State
  private hasLogs = false;
  private currentMappings: Record<string, string> = {};
  private currentRules: string[] = [];
  private capturedSections: string[] = [];

  constructor() {
    this.initDOMElements();
    this.initEventListeners();
    this.exposeGlobalAPI();
    
    // Add welcome log
    setTimeout(async () => {
      this.addLog('Panel de calibración cargado correctamente. Listo para configuración.', 'success');
      
      // Restore previously captured URL
      const savedUrl = localStorage.getItem('calibracion_url');
      if (savedUrl) {
        if (this.inputLinkDirecto) {
          this.inputLinkDirecto.value = savedUrl;
        }
        (window as any).capturedUrl = savedUrl;
        this.addLog(`Detectada URL registrada anteriormente: "${savedUrl}"`, 'info');
      }
      
      const casa = this.selectCasa?.value || '';
      const depto = this.selectDeporte?.value || '';
      if (casa && depto) {
        await this.loadMappings();
      }
      await this.loadMarkets();
      this.populateSeccionesDropdown();
      this.updateMercadoSelectHighlight();
    }, 400);
  }

  /**
   * Initializes all required DOM elements references.
   */
  private initDOMElements(): void {
    this.selectCasa = document.getElementById('select-casa') as HTMLSelectElement;
    this.selectDeporte = document.getElementById('select-deporte') as HTMLSelectElement;
    this.btnCapturarInicial = document.getElementById('btn-capturar-inicial') as HTMLButtonElement;
    this.btnTraerAlFrente = document.getElementById('btn-traer-al-frente') as HTMLButtonElement;
    this.inputLinkDirecto = document.getElementById('input-link-directo') as HTMLInputElement;
    
    this.logsConsole = document.getElementById('logs-console') as HTMLDivElement;
    this.btnClearLogs = document.getElementById('btn-clear-logs') as HTMLButtonElement;
    this.btnCopyLogs = document.getElementById('btn-copy-logs') as HTMLButtonElement;
    
    this.btnCapturarDesplazamiento = document.getElementById('btn-capturar-desplazamiento') as HTMLButtonElement;
    this.btnProbarStep1 = document.getElementById('btn-probar-step-1') as HTMLButtonElement;
    this.btnCapturarEsquina = document.getElementById('btn-capturar-esquina') as HTMLButtonElement;
    
    this.selectMercado = document.getElementById('select-mercado') as HTMLSelectElement;
    this.selectSeccion = document.getElementById('select-seccion') as HTMLSelectElement;
    this.btnEnlazarStep2 = document.getElementById('btn-enlazar-step-2') as HTMLButtonElement;
    this.btnProbarStep2 = document.getElementById('btn-probar-step-2') as HTMLButtonElement;
    
    this.inputPruebaDesplegar = document.getElementById('input-prueba-desplegar') as HTMLInputElement;
    this.btnProbarStep3 = document.getElementById('btn-probar-step-3') as HTMLButtonElement;
    
    this.inputPruebaFinal = document.getElementById('input-prueba-final') as HTMLInputElement;
    this.btnProbarStep4 = document.getElementById('btn-probar-step-4') as HTMLButtonElement;
    
    this.btnCalibrarCasa = document.getElementById('btn-calibrar-casa') as HTMLButtonElement;
  }

  /**
   * Configures interaction event listeners.
   */
  private initEventListeners(): void {
    // Top config updates
    this.selectCasa?.addEventListener('change', () => this.handleConfigChange());
    this.selectDeporte?.addEventListener('change', () => this.handleConfigChange());

    // Auto-select corresponding section when a market is chosen
    this.selectMercado?.addEventListener('change', () => {
      const mercado = this.selectMercado?.value || '';
      if (mercado && this.currentMappings && this.currentMappings[mercado]) {
        const seccionName = this.currentMappings[mercado];
        if (this.selectSeccion) {
          this.selectSeccion.value = seccionName;
          this.addLog(`[AUTO-SELECCIÓN] Se enlazó Mercado "${mercado}" a Sección por defecto: "${seccionName}"`, 'success');
        }
      }
      this.updateMercadoSelectHighlight();
      
      // Guardar temporalmente para el LLM
      if (mercado) {
        fetch('http://localhost:5174/set_mercado', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mercado })
        }).catch(() => {});
      }
    });

    // Row 1 buttons
    this.btnCapturarInicial?.addEventListener('click', () => {
      this.captureActiveTab();
    });
    this.btnTraerAlFrente?.addEventListener('click', () => {
      this.bringToFront();
    });

    // Listen to manual link changes
    this.inputLinkDirecto?.addEventListener('input', () => {
      const url = this.inputLinkDirecto?.value.trim() || '';
      const casa = this.selectCasa?.value || '';
      
      if (!url) {
        localStorage.removeItem('calibracion_url');
        delete (window as any).capturedUrl;
        // Limpiar url_capturada en el servidor
        fetch('http://localhost:5174/set_url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: '' })
        }).catch(() => {});
        this.addLog('Enlace directo limpiado.', 'warning');
        return;
      }
      
      try {
        new URL(url);
      } catch {
        // User might be still typing, don't show error yet
        return;
      }

      localStorage.setItem('calibracion_url', url);
      (window as any).capturedUrl = url;

      // Actualizar url_capturada en el servidor Python
      fetch('http://localhost:5174/set_url', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url })
      }).catch(() => {});

      this.addLog(`✓ Enlace directo actualizado: "${url}"`, 'success');
    });

    // Console controls
    this.btnClearLogs?.addEventListener('click', () => this.clearLogs());
    this.btnCopyLogs?.addEventListener('click', () => this.copyLogsToClipboard());

    // Timeline Step 1
    this.btnCapturarDesplazamiento?.addEventListener('click', () => {
      this.captureDisplacementPoints();
    });
    this.btnProbarStep1?.addEventListener('click', () => {
      this.testDisplacementPoints();
    });

    // Capturar esquina superior izquierda del viewport del navegador
    this.btnCapturarEsquina?.addEventListener('click', () => {
      this.captureViewportOrigin();
    });
    // Step 2 Link button
    this.btnEnlazarStep2?.addEventListener('click', async () => {
      const casa = this.selectCasa?.value || '';
      const deporte = this.selectDeporte?.value || '';
      const mercado = this.selectMercado?.value || '';
      const seccion = this.selectSeccion?.value || '';

      if (!casa || !deporte || !mercado || !seccion) {
        this.addLog('ERROR: Debe seleccionar Casa, Deporte, Mercado y Sección para poder enlazar.', 'error');
        alert('Por favor, seleccione todos los campos de Paso 2 antes de enlazar.');
        return;
      }

      this.addLog(`Guardando enlace para Mercado: "${mercado}" en la Sección: "${seccion.toUpperCase()}"...`, 'info');

      try {
        const response = await fetch('http://localhost:5174/save_mapping', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ casa, deporte, mercado, seccion })
        });
        const result = await response.json();
        if (response.ok && result.status === 'success') {
          this.addLog(`✓ ${result.message}`, 'success');
          this.addLog(`📂 Archivo actualizado: calibracion_mercados.json`, 'info');
          
          // Reload mappings, update markets highlight, and refresh dropdown options
          await this.loadMappings();
          await this.loadMarkets();
          this.populateSeccionesDropdown();
          
          alert(`¡✓ Enlace guardado exitosamente!\n\nMercado: ${mercado}\nSección: ${seccion}`);
        } else {
          throw new Error(result.message || 'Error guardando en el servidor.');
        }
      } catch (err: any) {
        this.addLog(`[ERROR] No se pudo guardar el enlace. Detalle: ${err.message || err}`, 'error');
      }
    });

    // Step 2 Test button
    this.btnProbarStep2?.addEventListener('click', async () => {
      const casa = this.selectCasa?.value || '';
      const deporte = this.selectDeporte?.value || '';
      const mercado = this.selectMercado?.value || '';

      if (!casa || !deporte || !mercado) {
        this.addLog('ERROR: Debe seleccionar Casa, Deporte y el Mercado enlazado para realizar la prueba.', 'error');
        alert('Seleccione Casa, Deporte y el Mercado de Paso 2 primero.');
        return;
      }

      this.addLog(`[PRUEBA 2] Iniciando prueba física de scroll y posicionamiento para el Mercado: "${mercado}"...`, 'warning');
      
      this.addLog(`Preparando ventana: Forzando a primer plano la página de ${casa.toUpperCase()}...`, 'info');
      await this.bringToFront();

      if (this.btnProbarStep2) {
        this.btnProbarStep2.disabled = true;
        this.btnProbarStep2.textContent = 'Probando 2 (En ejecución)...';
      }

      try {
        const url = this.inputLinkDirecto?.value.trim() || '';
        let debugPort: string | null = this.lastDebugPort || null;
        
        if (!debugPort) {
          const profileMap: Record<string, string> = { 'pinnacle': 'k1c4bb9v', 'tinbet': 'k1c5cpeo' };
          const profileId = profileMap[casa.toLowerCase()];
          if (profileId) {
            try {
              const controller = new AbortController();
              const timeoutId = setTimeout(() => controller.abort(), 1000);
              const response = await fetch(`http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`, { signal: controller.signal });
              clearTimeout(timeoutId);
              const data = await response.json();
              if (data.code === 0 && data.data && data.data.debug_port) {
                debugPort = data.data.debug_port;
                this.lastDebugPort = debugPort;
                this.addLog(`[AUTO-DETECT] AdsPower detectado en puerto: ${debugPort}`, 'info');
              }
            } catch (e) {}
          }
        }

        const payload = { casa, deporte, mercado, url, debug_port: debugPort };
        const response = await fetch('http://localhost:5174/test_mapping', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });

        if (!response.body) {
           throw new Error("No se pudo iniciar el stream de prueba.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          
          const textChunk = decoder.decode(value);
          const lines = textChunk.split('\n');
          
          for (const line of lines) {
            if (line.trim().startsWith('data: ')) {
               const data = line.substring(line.indexOf('data: ') + 6).trim();
               if (data.startsWith('SUCCESS|')) {
                  const msg = data.substring(8);
                  this.addLog(`✓ ${msg}`, 'success');
                  alert(`¡✓ Prueba 2 Finalizada!\n\nEl cursor se ubicó correctamente en el centro del mercado.`);
               } else if (data.startsWith('ERROR|')) {
                  const errMsg = data.substring(6);
                  this.addLog(`[ERROR] en prueba: ${errMsg}`, 'error');
                  alert(`Error en la prueba: ${errMsg}`);
               } else if (data.startsWith('TRACE|')) {
                  const traceMsg = data.substring(6);
                  this.addLog(`   ${traceMsg}`, 'error');
               } else if (data) {
                  this.addLog(`[PRUEBA 2] ${data}`, 'info');
               }
            }
          }
        }
      } catch (err: any) {
        console.error("Error en btnProbarStep2:", err);
        const errMsg = err.message || err;
        this.addLog(`[ERROR] Fallo en la prueba de mapeo. Detalle: ${err.name || 'Error'} - ${errMsg}`, 'error');
        if (errMsg.toLowerCase().includes('fetch') || errMsg.toLowerCase().includes('network') || errMsg.toLowerCase().includes('failed to')) {
          this.addLog(`[CONSEJO] Si se cortó la conexión ('network error'), revisa el archivo de registro local en "d:\\100k\\calibracion\\ultimo_error_mapeo.txt" o la terminal de Python para ver el error exacto que provocó la caída.`, 'warning');
        }
        if (err.stack) {
          this.addLog(`[DETALLE JS STACK]:`, 'error');
          err.stack.split('\n').forEach((s: string) => {
            if (s.trim()) this.addLog(`   ${s.trim()}`, 'error');
          });
        }
      } finally {
        if (this.btnProbarStep2) {
          this.btnProbarStep2.disabled = false;
          this.btnProbarStep2.textContent = 'Probar 2';
        }
      }
    });

    // Timeline Step 3
    this.btnProbarStep3?.addEventListener('click', async () => {
      const casa = this.selectCasa?.value || '';
      const deporte = this.selectDeporte?.value || '';
      const mercado = this.selectMercado?.value || '';

      if (!casa || !deporte || !mercado) {
        this.addLog('Paso 3 [Error]: Seleccione Casa, Deporte y el Mercado enlazado (Paso 2) para realizar la prueba.', 'error');
        return;
      }

      this.addLog(`[PRUEBA 3] Iniciando prueba física de botones para el Mercado: "${mercado}"...`, 'warning');
      
      this.addLog(`Preparando ventana: Forzando a primer plano la página de ${casa.toUpperCase()}...`, 'info');
      await this.bringToFront();

      if (this.btnProbarStep3) {
        this.btnProbarStep3.disabled = true;
        this.btnProbarStep3.textContent = 'Probando 3 (En ejecución)...';
      }

      try {
        const url = this.inputLinkDirecto?.value.trim() || '';
        let debugPort: string | null = this.lastDebugPort || null;
        
        if (!debugPort) {
          const profileMap: Record<string, string> = { 'pinnacle': 'k1c4bb9v', 'tinbet': 'k1c5cpeo' };
          const profileId = profileMap[casa.toLowerCase()];
          if (profileId) {
            try {
              const controller = new AbortController();
              const timeoutId = setTimeout(() => controller.abort(), 1000);
              const response = await fetch(`http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`, { signal: controller.signal });
              clearTimeout(timeoutId);
              const data = await response.json();
              if (data.code === 0 && data.data && data.data.debug_port) {
                debugPort = data.data.debug_port;
                this.lastDebugPort = debugPort;
                this.addLog(`[AUTO-DETECT] AdsPower detectado en puerto: ${debugPort}`, 'info');
              }
            } catch (e) {}
          }
        }

        const payload = { casa, deporte, mercado, url, debug_port: debugPort };
        const response = await fetch('http://localhost:5174/test_step3', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });

        if (!response.body) {
           throw new Error("No se pudo iniciar el stream de prueba.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          const lines = chunk.split('\n\n');
          for (const line of lines) {
            if (line.startsWith('data: ')) {
              const msg = line.substring(6).trim();
              if (!msg) continue;
              if (msg.startsWith('ERROR|')) {
                this.addLog(msg.substring(6), 'error');
              } else if (msg.startsWith('SUCCESS|')) {
                this.addLog(msg.substring(8), 'success');
              } else if (msg.startsWith('TRACE|')) {
                console.error(msg.substring(6));
              } else if (msg.includes('⚠')) {
                this.addLog(msg, 'warning');
              } else if (msg.includes('✓')) {
                this.addLog(msg, 'success');
              } else {
                this.addLog(msg, 'info');
              }
            }
          }
        }
      } catch (err: any) {
        console.error("Error en btnProbarStep3:", err);
        const errMsg = err.message || err;
        this.addLog(`Error de conexión al servidor Python: ${errMsg}`, 'error');
        if (errMsg.includes("Failed to fetch") || errMsg.includes("network error")) {
          this.addLog(`Posible fallo interno. Revise 'ultimo_error_mapeo.txt' en la carpeta backend para ver el traceback.`, 'warning');
        }
      } finally {
        if (this.btnProbarStep3) {
          this.btnProbarStep3.disabled = false;
          this.btnProbarStep3.textContent = 'Probar 3';
        }
      }
    });

    // Timeline Step 4
    this.btnProbarStep4?.addEventListener('click', async () => {
      const valorInput = this.inputPruebaFinal?.value?.trim() || '';
      const mercado = valorInput;
      const casa = this.selectCasa?.value || '';
      const deporte = this.selectDeporte?.value || '';
      const seccion = this.selectSeccion?.value || '';

      if (!casa || !deporte || !mercado) {
        this.addLog('Paso 4 [Error]: Seleccione Casa, Deporte y asegúrese de que el mercado esté ingresado en el input.', 'error');
        return;
      }

      this.addLog(`[PRUEBA 4] Iniciando prueba de detección de cuota final para el Mercado: "${mercado}"...`, 'warning');
      
      if (this.btnProbarStep4) {
        this.btnProbarStep4.disabled = true;
        this.btnProbarStep4.textContent = 'Probando 4 (En ejecución)...';
      }

      try {
        const url = this.inputLinkDirecto?.value.trim() || '';
        let debugPort: string | null = this.lastDebugPort || null;
        
        if (!debugPort) {
          const profileMap: Record<string, string> = { 'pinnacle': 'k1c4bb9v', 'tinbet': 'k1c5cpeo' };
          const profileId = profileMap[casa.toLowerCase()];
          if (profileId) {
            try {
              const controller = new AbortController();
              const timeoutId = setTimeout(() => controller.abort(), 1000);
              const response = await fetch(`http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`, { signal: controller.signal });
              clearTimeout(timeoutId);
              const data = await response.json();
              if (data.code === 0 && data.data && data.data.debug_port) {
                debugPort = data.data.debug_port;
                this.lastDebugPort = debugPort;
                this.addLog(`[AUTO-DETECT] AdsPower detectado en puerto: ${debugPort}`, 'info');
              }
            } catch (e) {}
          }
        }

        const payload = { casa, deporte, mercado, seccion, url, debug_port: debugPort };
        const response = await fetch('http://localhost:5174/test_step4', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });

        if (!response.body) {
           throw new Error("No se pudo iniciar el stream de prueba.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          const lines = chunk.split('\n\n');
          for (const line of lines) {
            if (line.startsWith('data: ')) {
              const msg = line.substring(6).trim();
              if (!msg) continue;
              if (msg.startsWith('ERROR|')) {
                this.addLog(msg.substring(6), 'error');
              } else if (msg.startsWith('SUCCESS|')) {
                this.addLog(msg.substring(8), 'success');
              } else if (msg.startsWith('TRACE|')) {
                console.error(msg.substring(6));
              } else if (msg.includes('⚠')) {
                this.addLog(msg, 'warning');
              } else if (msg.includes('✓')) {
                this.addLog(msg, 'success');
              } else {
                this.addLog(msg, 'info');
              }
            }
          }
        }
      } catch (err: any) {
        console.error("Error en btnProbarStep4:", err);
        const errMsg = err.message || err;
        this.addLog(`Error de conexión al servidor Python: ${errMsg}`, 'error');
      } finally {
        if (this.btnProbarStep4) {
          this.btnProbarStep4.disabled = false;
          this.btnProbarStep4.textContent = 'Probar 4';
        }
      }
    });

    // Footer main execute button
    this.btnCalibrarCasa?.addEventListener('click', () => {
      const casa = this.selectCasa?.value || '';
      const deporte = this.selectDeporte?.value || '';
      
      if (!casa || !deporte) {
        this.addLog('ERROR: Seleccione una Casa de Apuestas y un Deporte antes de iniciar la calibración general.', 'error');
      } else {
        this.addLog(`[INICIO CALIBRACIÓN] Iniciando proceso automatizado de calibración general para ${casa.toUpperCase()} (${deporte.toUpperCase()})...`, 'success');
      }
    });
  }

  /**
   * Logs a message if top config changes.
   */
  private async handleConfigChange(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';
    if (casa && depto) {
      this.addLog(`Entorno de calibración establecido en: ${casa.toUpperCase()} / ${depto.toUpperCase()}`, 'info');
      await this.loadMappings();
      await this.loadMarkets();
      this.capturedSections = [];
      this.populateSeccionesDropdown();
    }
  }

  /**
   * Adds a beautiful log line to the system log container.
   * @param message Text to display
   * @param type Level/type of the log (info, success, warning, error)
   */
  public addLog(message: string, type: LogType = 'info'): void {
    if (!this.logsConsole) return;

    // Remove empty placeholder on first log
    if (!this.hasLogs) {
      const emptyMsg = this.logsConsole.querySelector('.log-empty');
      if (emptyMsg) {
        this.logsConsole.removeChild(emptyMsg);
      }
      this.hasLogs = true;
    }

    // Create log line
    const logLine = document.createElement('div');
    logLine.className = `log-line ${type}`;

    // Timestamp
    const now = new Date();
    const timeStr = now.toTimeString().split(' ')[0];
    const timestampSpan = document.createElement('span');
    timestampSpan.className = 'log-timestamp';
    timestampSpan.textContent = `[${timeStr}]`;

    // Badge
    const badgeSpan = document.createElement('span');
    badgeSpan.className = 'log-badge';
    badgeSpan.textContent = type;

    // Content
    const contentSpan = document.createElement('span');
    contentSpan.className = 'log-content';
    contentSpan.textContent = message;

    // Append all
    logLine.appendChild(timestampSpan);
    logLine.appendChild(badgeSpan);
    logLine.appendChild(contentSpan);

    this.logsConsole.appendChild(logLine);

    // Auto-scroll to bottom
    this.logsConsole.scrollTop = this.logsConsole.scrollHeight;
  }

  /**
   * Clears all entries in the console and restores the placeholder.
   */
  private clearLogs(): void {
    if (!this.logsConsole) return;
    this.logsConsole.innerHTML = '';
    
    const emptyMsg = document.createElement('div');
    emptyMsg.className = 'log-empty';
    emptyMsg.textContent = 'Consola vaciada. Esperando nuevas acciones...';
    
    this.logsConsole.appendChild(emptyMsg);
    this.hasLogs = false;
  }

  /**
   * Copies the raw log messages to the user clipboard.
   */
  private copyLogsToClipboard(): void {
    if (!this.logsConsole) return;
    
    const lines = this.logsConsole.querySelectorAll('.log-line');
    if (lines.length === 0 || !this.hasLogs) {
      this.addLog('No hay logs para copiar.', 'warning');
      return;
    }

    let textToCopy = '';
    lines.forEach((line) => {
      const timestamp = line.querySelector('.log-timestamp')?.textContent || '';
      const type = line.querySelector('.log-badge')?.textContent || '';
      const text = line.querySelector('.log-content')?.textContent || '';
      textToCopy += `${timestamp} [${type.toUpperCase()}] ${text}\n`;
    });

    navigator.clipboard.writeText(textToCopy)
      .then(() => {
        this.addLog('¡Logs copiados al portapapeles con éxito!', 'success');
      })
      .catch((err) => {
        this.addLog(`Error al copiar los logs: ${err}`, 'error');
      });
  }

  /**
   * Exposes dynamic methods to the global `window` object.
   * This is extremely useful for python automation or background workers
   * to send live status logs to the active web panel!
   */
  private exposeGlobalAPI(): void {
    (window as any).addSystemLog = (message: string, type: LogType = 'info') => {
      this.addLog(message, type);
    };

    (window as any).clearSystemLogs = () => {
      this.clearLogs();
    };
  }

  /**
   * Scans AdsPower (SunBrowser) to detect the open tab matching the selected bookmaker.
   * If unable to connect automatically (CORS, offline), falls back to manual entry.
   */
  private async captureActiveTab(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';

    if (!casa || !depto) {
      const msg = 'Debe seleccionar una Casa de Apuestas y un Deporte antes de realizar la captura.';
      this.addLog(`ERROR: ${msg}`, 'error');
      alert(`Por favor, seleccione una Casa de Apuestas y un Deporte antes de realizar la captura.`);
      return;
    }

    // Novedad: Si el usuario ya colocó manualmente un enlace, lo capturamos inmediatamente
    const currentInputVal = this.inputLinkDirecto?.value.trim() || '';
    if (currentInputVal) {
      localStorage.setItem('calibracion_url', currentInputVal);
      (window as any).capturedUrl = currentInputVal;

      // Registrar url_capturada en el servidor Python para todos los endpoints
      try {
        await fetch('http://localhost:5174/set_url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: currentInputVal })
        });
        this.addLog(`✓ URL capturada: "${currentInputVal}"`, 'success');
      } catch (e) {
        this.addLog(`[AVISO] No se pudo registrar URL en servidor: ${e}`, 'warning');
      }

      await this.fetchSections();
      alert(`¡✓ Captura exitosa!\n\nEnlace: ${currentInputVal}`);
      return;
    }

    this.addLog(`Iniciando escaneo de SunBrowser (AdsPower) para la casa "${casa.toUpperCase()}"...`, 'info');

    // Mapped active profile IDs from our environment configurations
    const profileMap: Record<string, string> = {
      'pinnacle': 'k1c4bb9v',
      'tinbet': 'k1c5cpeo'
    };

    const profileId = profileMap[casa.toLowerCase()];
    if (!profileId) {
      this.addLog(`[AVISO] El perfil de AdsPower para "${casa.toUpperCase()}" no está preconfigurado. Iniciando captura manual directa...`, 'warning');
      this.triggerManualFallback(casa);
      return;
    }

    try {
      // 1. Query AdsPower local API to fetch the debug port of the active profile
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 2500);

      const activeApiUrl = `http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`;
      const response = await fetch(activeApiUrl, { signal: controller.signal });
      clearTimeout(timeoutId);

      const data = await response.json();
      if (data.code !== 0 || !data.data || !data.data.debug_port) {
        throw new Error(data.msg || 'El perfil no está activo.');
      }

      const debugPort = data.data.debug_port;
      this.lastDebugPort = debugPort;
      this.addLog(`¡Conectado exitosamente con AdsPower en el puerto de depuración ${debugPort}! Buscando pestaña...`, 'info');

      // 2. Query the Chrome DevTools endpoint to list all open tabs in that profile instance
      const tabsController = new AbortController();
      const tabsTimeoutId = setTimeout(() => tabsController.abort(), 2500);

      const tabsResponse = await fetch(`http://127.0.0.1:${debugPort}/json`, { signal: tabsController.signal });
      clearTimeout(tabsTimeoutId);

      const tabs = await tabsResponse.json() as Array<{ title: string, url: string, id: string }>;
      this.addLog(`Escaneando ${tabs.length} pestañas abiertas en la ventana de depuración...`, 'info');

      // 3. Find the tab that contains the bookmaker's name in its URL
      const targetTab = tabs.find(tab => {
        const urlLower = tab.url.toLowerCase();
        return urlLower.includes(casa.toLowerCase());
      });

      if (targetTab) {
        const url = targetTab.url;
        
        // Synchronize Link Input field
        if (this.inputLinkDirecto) {
          this.inputLinkDirecto.value = url;
        }

        localStorage.setItem('calibracion_url', url);
        (window as any).capturedUrl = url;

        this.addLog(`✓ Página capturada con éxito: "${url}"`, 'success');
        
        // Ejecutar extracción automática de secciones
        await this.fetchSections();
        
        // Show success alert confirmation as requested
        alert(`¡✓ Captura de página exitosa!\n\nCasa: ${casa.toUpperCase()}\nDeporte: ${depto.toUpperCase()}\nEnlace: ${url}`);
      } else {
        this.addLog(`[AVISO] Conectado a SunBrowser, pero no se encontró ninguna pestaña que contenga "${casa.toUpperCase()}" en su URL.`, 'warning');
        this.triggerManualFallback(casa);
      }

    } catch (err) {
      this.addLog(`[AVISO] No se pudo conectar automáticamente a SunBrowser (API inactiva, perfil cerrado o bloqueo de CORS). Por favor, use la captura manual.`, 'warning');
      this.triggerManualFallback(casa);
    }
  }

  /**
   * Prompts the user to paste or enter the betting page URL manually when automated fetch is unavailable.
   */
  private async triggerManualFallback(casa: string): Promise<void> {
    const savedUrl = localStorage.getItem('calibracion_url') || '';
    const userUrl = prompt(
      `No se pudo autodetectar la pestaña de ${casa.toUpperCase()} en SunBrowser.\n\n` +
      `Por favor, pegue aquí la URL directa de la pestaña de ${casa.toUpperCase()} abierta en su navegador:`,
      savedUrl
    );

    if (userUrl === null) {
      this.addLog('Detección manual cancelada.', 'info');
      return;
    }

    const trimmedUrl = userUrl.trim();
    if (!trimmedUrl) {
      this.addLog('ERROR: La URL ingresada está vacía.', 'error');
      return;
    }

    try {
      new URL(trimmedUrl);
    } catch {
      this.addLog('ERROR: La dirección ingresada no tiene un formato de URL válido.', 'error');
      alert('Error: La dirección ingresada no tiene un formato de URL válido. Inténtelo de nuevo.');
      return;
    }

    if (!trimmedUrl.toLowerCase().includes(casa.toLowerCase())) {
      this.addLog(`[AVISO] La URL ingresada no contiene la palabra clave de la casa de apuestas ("${casa.toUpperCase()}").`, 'warning');
    }

    // Synchronize elements and save
    if (this.inputLinkDirecto) {
      this.inputLinkDirecto.value = trimmedUrl;
    }

    localStorage.setItem('calibracion_url', trimmedUrl);
    (window as any).capturedUrl = trimmedUrl;

    this.addLog(`✓ Página capturada manualmente con éxito: "${trimmedUrl}"`, 'success');
    
    // Ejecutar extracción automática de secciones
    await this.fetchSections();
    
    alert(`¡✓ Captura de página exitosa (Manual)!\n\nCasa: ${casa.toUpperCase()}\nEnlace: ${trimmedUrl}`);
  }

  /**
   * Envía una petición al servidor local backend en Python para traer la ventana de AdsPower
   * directamente al frente de tu pantalla.
   */
  private async bringToFront(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';
    
    if (!casa || !depto) {
      const msg = 'Debe seleccionar una Casa de Apuestas y un Deporte para poder ubicar y traer la ventana al frente.';
      this.addLog(`ERROR: ${msg}`, 'error');
      alert(msg);
      return;
    }

    const currentUrl = this.inputLinkDirecto?.value.trim() || '';
    this.addLog(`Enviando orden al servidor local para traer la ventana al frente...`, 'info');

    try {
      let debugPort: string | null = this.lastDebugPort || null;
      if (!debugPort) {
        const profileMap: Record<string, string> = {
          'pinnacle': 'k1c4bb9v',
          'tinbet': 'k1c5cpeo'
        };
        const profileId = profileMap[casa.toLowerCase()];
        if (profileId) {
          try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 1000);
            const activeApiUrl = `http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`;
            const response = await fetch(activeApiUrl, { signal: controller.signal });
            clearTimeout(timeoutId);
            const data = await response.json();
            if (data.code === 0 && data.data && data.data.debug_port) {
              debugPort = data.data.debug_port;
              this.lastDebugPort = debugPort;
            }
          } catch (e) { /* ignorar */ }
        }
      }

      const payload = {
        casa: casa,
        url: currentUrl,
        debug_port: debugPort
      };

      const serverController = new AbortController();
      const serverTimeout = setTimeout(() => serverController.abort(), 25000);

      const serverResponse = await fetch('http://localhost:5174/bring_to_front', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(payload),
        signal: serverController.signal
      });
      
      clearTimeout(serverTimeout);

      const result = await serverResponse.json();
      if (serverResponse.ok) {
        this.addLog(`✓ ${result.message}`, 'success');
      } else {
        throw new Error(result.message || 'Error del lado del servidor local.');
      }

    } catch (err: any) {
      if (err.name === 'AbortError') {
        this.addLog(`[ERROR] Timeout esperando respuesta de 'server_frente.py'. Verifique que el script esté ejecutándose en el puerto 5174.`, 'error');
      } else {
        this.addLog(`[ERROR] No se pudo traer la ventana al frente. Detalles: ${err.message || err}. (¿Está server_frente.py corriendo?)`, 'error');
      }
    }
  }

  /**
   * Conecta con el servidor local para realizar la captura absoluta del ratón
   * mediante un flujo continuo de datos (Stream).
   */
  private async captureDisplacementPoints(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';

    if (!casa || !depto) {
      this.addLog('ERROR: Debe seleccionar una Casa de Apuestas y un Deporte para organizar los puntos de desplazamiento.', 'error');
      alert('Seleccione Casa y Deporte primero.');
      return;
    }

    this.addLog(`[MODO CALIBRACIÓN] Activado para ${casa.toUpperCase()} > ${depto.toUpperCase()}.`, 'warning');
    
    // Novedad: Traer la ventana de la casa de apuestas al frente automáticamente
    this.addLog(`Preparando ventana: Forzando a primer plano la página de ${casa.toUpperCase()}...`, 'info');
    await this.bringToFront();
    
    if (this.btnCapturarDesplazamiento) {
        this.btnCapturarDesplazamiento.disabled = true;
        this.btnCapturarDesplazamiento.textContent = 'Capturando (Mueve el mouse y espera 3s)...';
    }

    try {
      const payload = { casa, deporte: depto, puntos: 5 };
      const response = await fetch('http://localhost:5174/capture_mouse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!response.body) {
         throw new Error("No se pudo iniciar el stream. (Cuerpo vacío)");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        
        const textChunk = decoder.decode(value);
        const lines = textChunk.split('\n');
        
        for (const line of lines) {
          if (line.trim().startsWith('data: ')) {
             const data = line.substring(line.indexOf('data: ') + 6).trim();
             if (data.startsWith('SUCCESS|')) {
                const filepath = data.substring(8); // quita 'SUCCESS|'
                this.addLog(`✓ Proceso completado exitosamente.`, 'success');
                this.addLog(`📂 Archivo guardado en: ${filepath}`, 'info');
             } else if (data.startsWith('ERROR|')) {
                const errMsg = data.substring(6);
                this.addLog(`[ERROR] en backend: ${errMsg}`, 'error');
             } else if (data.startsWith('TRACE|')) {
                const traceMsg = data.substring(6);
                this.addLog(`   ${traceMsg}`, 'error');
             } else if (data) {
                // Mensajes de log normales desde el backend
                this.addLog(`[SENSOR] ${data}`, 'info');
             }
          }
        }
      }
    } catch (err: any) {
      console.error("Error en captureDisplacementPoints:", err);
      this.addLog(`[ERROR] No se pudo conectar al capturador de mouse. Detalle: ${err.name || 'Error'} - ${err.message || err}`, 'error');
      if (err.stack) {
        this.addLog(`[DETALLE JS STACK]:`, 'error');
        err.stack.split('\n').forEach((s: string) => {
          if (s.trim()) this.addLog(`   ${s.trim()}`, 'error');
        });
      }
    } finally {
      if (this.btnCapturarDesplazamiento) {
        this.btnCapturarDesplazamiento.disabled = false;
        this.btnCapturarDesplazamiento.textContent = 'Capturar punto de desplazamiento';
      }
    }
  }

  /**
   * Conecta con el servidor local para realizar la prueba de los 5 puntos
   * moviendo el mouse a través del hardware Arduino.
   */
  private async testDisplacementPoints(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';

    if (!casa || !depto) {
      this.addLog('ERROR: Debe seleccionar una Casa de Apuestas y un Deporte para probar los puntos de desplazamiento.', 'error');
      alert('Seleccione Casa y Deporte primero.');
      return;
    }

    this.addLog(`[PRUEBA 1] Iniciando prueba física con Arduino para ${casa.toUpperCase()} > ${depto.toUpperCase()}...`, 'warning');
    
    // Novedad: Traer la ventana de la casa de apuestas al frente automáticamente
    this.addLog(`Preparando ventana: Forzando a primer plano la página de ${casa.toUpperCase()}...`, 'info');
    await this.bringToFront();
    
    if (this.btnProbarStep1) {
        this.btnProbarStep1.disabled = true;
        this.btnProbarStep1.textContent = 'Probando (Manos fuera del mouse)...';
    }

    try {
      const payload = { casa, deporte: depto };
      const response = await fetch('http://localhost:5174/test_mouse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!response.body) {
         throw new Error("No se pudo iniciar el stream. (Cuerpo vacío)");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        
        const textChunk = decoder.decode(value);
        const lines = textChunk.split('\n');
        
        for (const line of lines) {
          if (line.trim().startsWith('data: ')) {
             const data = line.substring(line.indexOf('data: ') + 6).trim();
             if (data.startsWith('SUCCESS|')) {
                const msg = data.substring(8);
                this.addLog(`✓ ${msg}`, 'success');
             } else if (data.startsWith('ERROR|')) {
                const errMsg = data.substring(6);
                this.addLog(`[ERROR] en hardware/backend: ${errMsg}`, 'error');
             } else if (data.startsWith('TRACE|')) {
                const traceMsg = data.substring(6);
                this.addLog(`   ${traceMsg}`, 'error');
             } else if (data) {
                // Mensajes de log normales desde el backend
                this.addLog(`[ARDUINO] ${data}`, 'info');
             }
          }
        }
      }
    } catch (err: any) {
      console.error("Error en testDisplacementPoints:", err);
      this.addLog(`[ERROR] No se pudo conectar al probador de mouse. Detalle: ${err.name || 'Error'} - ${err.message || err}`, 'error');
      if (err.stack) {
        this.addLog(`[DETALLE JS STACK]:`, 'error');
        err.stack.split('\n').forEach((s: string) => {
          if (s.trim()) this.addLog(`   ${s.trim()}`, 'error');
        });
      }
    } finally {
      if (this.btnProbarStep1) {
        this.btnProbarStep1.disabled = false;
        this.btnProbarStep1.textContent = 'Probar 1';
      }
    }
  }

  /**
   * Captura la esquina superior izquierda del viewport del navegador.
   * Llama al endpoint /capture_viewport_origin que detecta cuando el mouse
   * se queda inmóvil durante 3 segundos seguidos.
   */
  private async captureViewportOrigin(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';

    if (!casa || !depto) {
      this.addLog('ERROR: Seleccione Casa y Deporte antes de capturar la esquina del viewport.', 'error');
      alert('Seleccione Casa y Deporte primero.');
      return;
    }

    const btn = this.btnCapturarEsquina;
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Buscando reposo...';
      btn.setAttribute('data-original-border', btn.style.borderColor || '');
      btn.setAttribute('data-original-color', btn.style.color || '');
    }

    this.addLog('⚠ Mueve el cursor a la ESQUINA SUPERIOR IZQUIERDA del viewport del navegador y déjalo inmóvil por 3 segundos...', 'warning');

    try {
      const payload = { casa, deporte: depto };
      const response = await fetch('http://localhost:5174/capture_viewport_origin', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!response.body) {
        throw new Error('No se pudo iniciar el stream. (Cuerpo vacío)');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        const textChunk = decoder.decode(value);
        const lines = textChunk.split('\n');

        for (const line of lines) {
          if (line.trim().startsWith('data: ')) {
            const data = line.substring(line.indexOf('data: ') + 6).trim();
            if (data.startsWith('SUCCESS|')) {
              const msg = data.substring(8);
              this.addLog(`✓ ESQUINA CAPTURADA: ${msg}`, 'success');
              if (btn) {
                btn.textContent = '✓ Capturado';
                btn.style.borderColor = '#10b981';
                btn.style.color = '#10b981';
              }
            } else if (data.startsWith('ERROR|')) {
              const errMsg = data.substring(6);
              this.addLog(`[ERROR] ${errMsg}`, 'error');
              if (btn) {
                btn.textContent = '❌ Error';
                btn.style.borderColor = '#ef4444';
                btn.style.color = '#ef4444';
              }
            } else if (data.startsWith('TRACE|')) {
              const traceMsg = data.substring(6);
              this.addLog(`   ${traceMsg}`, 'error');
            } else if (data.includes('Detectando reposo...')) {
              const match = data.match(/Detectando reposo\.\.\. (\d+)s/);
              if (match && btn) {
                btn.textContent = `Inmóvil: ${match[1]}/3s`;
              }
              this.addLog(`[ESQUINA] ${data}`, 'info');
            } else if (data.includes('Movimiento detectado')) {
              if (btn) {
                btn.textContent = '¡Quieto! 0/3s';
                btn.style.borderColor = '#f59e0b';
                btn.style.color = '#f59e0b';
              }
              this.addLog(`[ESQUINA] ${data}`, 'warning');
            } else if (data) {
              this.addLog(`[ESQUINA] ${data}`, 'info');
            }
          }
        }
      }
    } catch (err: any) {
      console.error("Error en captureViewportOrigin:", err);
      this.addLog(`[ERROR] No se pudo conectar al capturador de esquina. Detalle: ${err.name || 'Error'} - ${err.message || err}`, 'error');
      if (err.stack) {
        this.addLog(`[DETALLE JS STACK]:`, 'error');
        err.stack.split('\n').forEach((s: string) => {
          if (s.trim()) this.addLog(`   ${s.trim()}`, 'error');
        });
      }
    } finally {
      if (btn) {
        btn.disabled = false;
        setTimeout(() => {
          if (btn.textContent === '✓ Capturado' || btn.textContent === '❌ Error') {
            setTimeout(() => {
              btn.textContent = 'Capturar esquina';
              btn.style.borderColor = btn.getAttribute('data-original-border') || '#f59e0b';
              btn.style.color = btn.getAttribute('data-original-color') || '#f59e0b';
            }, 3000);
          } else {
            btn.textContent = 'Capturar esquina';
            btn.style.borderColor = btn.getAttribute('data-original-border') || '#f59e0b';
            btn.style.color = btn.getAttribute('data-original-color') || '#f59e0b';
          }
        }, 500);
      }
    }
  }

  /**
   * Conecta con el servidor local para extraer las secciones activas
   * desde el navegador vía CDP y poblar el combobox de Sección.
   */
  private async fetchSections(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const depto = this.selectDeporte?.value || '';
    const url = this.inputLinkDirecto?.value || '';

    if (!casa || !depto) {
      this.addLog('ERROR: Debe seleccionar una Casa de Apuestas y un Deporte para extraer las secciones.', 'error');
      alert('Seleccione Casa y Deporte primero.');
      return;
    }

    if (this.btnCapturarInicial) {
      this.btnCapturarInicial.disabled = true;
      this.btnCapturarInicial.innerHTML = 'Procesando...';
    }

    this.addLog(`Extrayendo secciones activas de ${casa.toUpperCase()}...`, 'info');

    try {
      if (!url) {
        throw new Error('Debe proporcionar un Enlace Directo de Calibración válido. No se puede extraer sin URL.');
      }

      let debugPort: string | null = this.lastDebugPort || null;
      
      // Auto-detectar debug_port si no lo tenemos aún
      if (!debugPort) {
        const profileMap: Record<string, string> = {
          'pinnacle': 'k1c4bb9v',
          'tinbet': 'k1c5cpeo'
        };
        const profileId = profileMap[casa.toLowerCase()];
        if (profileId) {
          try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 2000);
            const activeApiUrl = `http://local.adspower.net:50325/api/v1/browser/active?user_id=${profileId}`;
            const response = await fetch(activeApiUrl, { signal: controller.signal });
            clearTimeout(timeoutId);
            const data = await response.json();
            if (data.code === 0 && data.data && data.data.debug_port) {
              debugPort = data.data.debug_port;
              this.lastDebugPort = debugPort;
              this.addLog(`[AUTO-DETECT] AdsPower detectado en puerto: ${debugPort}`, 'info');
            }
          } catch (e) {
            console.warn("No se pudo obtener debug_port automáticamente de AdsPower", e);
          }
        }
      }

      const payload = {
        casa: casa,
        url: url,
        debug_port: debugPort
      };

      const serverController = new AbortController();
      // Incrementar timeout a 25s por si el backend necesita hacer el escaneo lento de fallback
      const serverTimeout = setTimeout(() => serverController.abort(), 25000);

      const serverResponse = await fetch('http://localhost:5174/get_sections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: serverController.signal
      });
      clearTimeout(serverTimeout);

      const result = await serverResponse.json();
      if (serverResponse.ok && result.status === 'success') {
        const sections: string[] = result.sections || [];
        this.capturedSections = sections;
        this.populateSeccionesDropdown();
        if (sections.length === 0) {
          this.addLog(`✓ Conexión exitosa, pero no se encontraron secciones (h3) en la página.`, 'warning');
        } else {
          this.addLog(`✓ Se extrajeron ${sections.length} secciones exitosamente.`, 'success');
          this.addLog(`Combo de sección actualizado con la captura y las registradas.`, 'info');
        }
      } else {
        throw new Error(result.message || 'Error desconocido al procesar secciones.');
      }
    } catch (err: any) {
      if (err.name === 'AbortError') {
        this.addLog(`[ERROR] Timeout esperando respuesta de 'server_frente.py'. Verifica la conexión.`, 'error');
      } else {
        this.addLog(`[ERROR] Fallo al extraer secciones. Detalle: ${err.message || err}`, 'error');
      }
    } finally {
      if (this.btnCapturarInicial) {
        this.btnCapturarInicial.disabled = false;
        this.btnCapturarInicial.innerHTML = `
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path>
          <circle cx="12" cy="13" r="4"></circle>
        </svg>
        Capturar`;
      }
    }
  }

  /**
   * Carga la lista completa de mercados importantes desde mercados_importantes.json.
   */
  private async loadMarkets(): Promise<void> {
    try {
      const response = await fetch('http://localhost:5174/get_markets');
      if (response.ok) {
        const result = await response.json();
        if (result.status === 'success' && this.selectMercado) {
          const markets: string[] = result.markets || [];
          this.selectMercado.innerHTML = '<option value="" disabled selected>Seleccione...</option>';
          markets.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m;
            opt.textContent = m;
            this.selectMercado!.appendChild(opt);
          });
          this.addLog(`✓ Se cargaron ${markets.length} mercados importantes de la configuración.`, 'success');
          this.updateAllMarketsColoring();
          this.updateMercadoSelectHighlight();
        }
      }
    } catch (e) {
      this.addLog('Aviso: No se pudieron cargar los mercados desde el backend. Usando lista estática.', 'warning');
    }
  }

  /**
   * Carga los mapeos guardados para la casa y deporte activos.
   */
  private async loadMappings(): Promise<void> {
    const casa = this.selectCasa?.value || '';
    const deporte = this.selectDeporte?.value || '';
    if (!casa || !deporte) return;

    try {
      const response = await fetch(`http://localhost:5174/get_mappings?casa=${casa}&deporte=${deporte}`);
      if (response.ok) {
        const result = await response.json();
        if (result.status === 'success') {
          this.currentMappings = result.mappings || {};
          this.currentRules = result.rules || [];
          this.addLog(`✓ Se cargaron ${Object.keys(this.currentMappings).length} mapeos y ${this.currentRules.length} reglas.`, 'success');
          this.updateAllMarketsColoring();
        }
      }
    } catch (e) {
      this.addLog('Aviso: No se pudieron cargar los mapeos guardados del backend.', 'warning');
    }
  }

  /**
   * Popula el combobox de sección con la unión de las detectadas en la captura
   * y las que ya estaban registradas en el JSON de mapeos.
   */
  private populateSeccionesDropdown(): void {
    if (!this.selectSeccion) return;

    const registeredSections = Object.values(this.currentMappings);
    // Unique union of captured sections and pre-registered sections
    const unionSections = Array.from(new Set([...this.capturedSections, ...registeredSections]));

    this.selectSeccion.innerHTML = '<option value="" disabled selected>Seleccione...</option>';
    unionSections.forEach(sec => {
      const opt = document.createElement('option');
      opt.value = sec;
      opt.textContent = sec;
      this.selectSeccion!.appendChild(opt);
    });
  }

  /**
   * Actualiza el color de fondo y texto de todas las opciones en el select de mercado
   */
  private updateAllMarketsColoring(): void {
    if (!this.selectMercado) return;
    Array.from(this.selectMercado.options).forEach(opt => {
      if (opt.disabled) return; // Skip the default disabled option
      
      const m = opt.value;
      opt.style.backgroundColor = '';
      opt.style.color = '';
      
      const slug = m.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
      const isLinked = this.currentMappings && this.currentMappings[m];
      const hasRule = this.currentRules && this.currentRules.includes(slug);
      
      if (isLinked && hasRule) {
        opt.style.backgroundColor = 'green';
        opt.style.color = 'white';
        opt.textContent = `${m} (Regla ✓)`;
      } else if (isLinked) {
        opt.style.backgroundColor = 'yellow';
        opt.style.color = 'black';
        opt.textContent = `${m} (Enlazado ✓)`;
      } else {
        opt.textContent = m;
      }
    });
  }

  /**
   * Actualiza el estilo del select de mercados según si el mercado elegido está enlazado o no.
   */
  private updateMercadoSelectHighlight(): void {
    if (!this.selectMercado) return;
    const mercado = this.selectMercado.value;
    const slug = mercado ? mercado.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') : '';
    
    this.selectMercado.style.backgroundColor = '';
    this.selectMercado.style.color = '';
    
    if (mercado && this.currentMappings && this.currentMappings[mercado]) {
      if (this.currentRules && this.currentRules.includes(slug)) {
        this.selectMercado.style.backgroundColor = 'green';
        this.selectMercado.style.color = 'white';
      } else {
        this.selectMercado.style.backgroundColor = 'yellow';
        this.selectMercado.style.color = 'black';
      }
    }
  }
}

// Bootstrap dashboard instance once DOM content is fully loaded
document.addEventListener('DOMContentLoaded', () => {
  new CalibrationDashboard();
});
