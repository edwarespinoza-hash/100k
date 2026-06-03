#include <EEPROM.h>

// ==========================================================
//   MOTOR BIOMIMÉTICO V7.1 - PRO (PROPORCIONAL Y SYNC)
// ==========================================================
int POLL = 10;          // 100Hz - Sincronía perfecta con USB

long actualAbsX = 0; 
long actualAbsY = 0;

const int MIN_CLICK_DUR = 45; 
const int MAX_CLICK_DUR = 95; 

float factorVelocidad = 1.0; 
bool botActivado = false; 

// Variables para tunear la física desde Python
// FASE 1: Trayecto largo (curvas suaves, dogleg)
float g_G1 = 7.0;
float g_W1 = 1.6;
float g_V1 = 100.0;

// FASE 2: Acercamiento (alineamiento, evitar overshoots)
float g_G2 = 8.0;
float g_W2 = 0.9;
float g_V2 = 15.0;

// FASE 3: Aterrizaje (precisión píxel)
float g_G3 = 0.5; // Esto es fuerza iman
float g_V3 = 1.1;

// COMPORTAMIENTO: Probabilidad de pausa (0 a 100) y duración en ms
float g_PauseProb = 100.0;
float g_PauseMin = 120.0;
float g_PauseMax = 250.0;
// ==========================================================

void setup() {
  Serial.begin(115200);
  pinMode(13, OUTPUT);
  randomSeed(analogRead(0));
  
  // Cargar pesos guardados si existen (usamos 0xB4 para la nueva estructura con Pausa Min/Max)
  if (EEPROM.read(1) == 0xB4) {
    int addr = 2;
    EEPROM.get(addr, g_G1); addr += sizeof(float);
    EEPROM.get(addr, g_W1); addr += sizeof(float);
    EEPROM.get(addr, g_V1); addr += sizeof(float);
    EEPROM.get(addr, g_G2); addr += sizeof(float);
    EEPROM.get(addr, g_W2); addr += sizeof(float);
    EEPROM.get(addr, g_V2); addr += sizeof(float);
    EEPROM.get(addr, g_G3); addr += sizeof(float);
    EEPROM.get(addr, g_V3); addr += sizeof(float);
    EEPROM.get(addr, g_PauseProb); addr += sizeof(float);
    EEPROM.get(addr, g_PauseMin); addr += sizeof(float);
    EEPROM.get(addr, g_PauseMax); addr += sizeof(float);
    
    // Sanity checks por si se lee basura o NaN
    if (isnan(g_G1) || g_G1 < 0 || g_G1 > 100) g_G1 = 7.0;
    if (isnan(g_W1) || g_W1 < 0 || g_W1 > 100) g_W1 = 1.6;
    if (isnan(g_V1) || g_V1 <= 0 || g_V1 > 127) g_V1 = 100.0;
    
    if (isnan(g_G2) || g_G2 < 0 || g_G2 > 100) g_G2 = 8.0;
    if (isnan(g_W2) || g_W2 < 0 || g_W2 > 100) g_W2 = 0.9;
    if (isnan(g_V2) || g_V2 <= 0 || g_V2 > 127) g_V2 = 15.0;
    
    if (isnan(g_G3) || g_G3 < 0 || g_G3 > 100) g_G3 = 0.5;
    if (isnan(g_V3) || g_V3 <= 0 || g_V3 > 127) g_V3 = 1.1;

    if (isnan(g_PauseProb) || g_PauseProb < 0 || g_PauseProb > 100) g_PauseProb = 100.0;
    if (isnan(g_PauseMin) || g_PauseMin < 0 || g_PauseMin > 2000) g_PauseMin = 120.0;
    if (isnan(g_PauseMax) || g_PauseMax < g_PauseMin || g_PauseMax > 2000) g_PauseMax = 250.0;
  }

  uint8_t estadoAnterior = EEPROM.read(0);
  if (estadoAnterior == 1) {
    botActivado = false;
    EEPROM.write(0, 0); 
    digitalWrite(13, HIGH); 
    Serial.println("DISABLED"); 
  } else {
    botActivado = true;
    EEPROM.write(0, 1); 
    for(int i = 0; i < 3; i++) { 
      digitalWrite(13, HIGH); delay(100); 
      digitalWrite(13, LOW); delay(100); 
    }
    Serial.println("READY");
  }
}

void loop() {
  if (Serial.available() > 0) {
    String data = Serial.readStringUntil('\n'); 
    data.trim(); 
    
    if (data.length() > 0) {
      if (!botActivado) {
        Serial.println("DISABLED"); 
        return; 
      }

      if (data.startsWith("MC,")) {
        int coma1 = data.indexOf(',');
        int coma2 = data.indexOf(',', coma1 + 1);
        if (coma1 != -1 && coma2 != -1) {
          long dx = data.substring(coma1 + 1, coma2).toInt();
          long dy = data.substring(coma2 + 1).toInt();
          ejecutarMovimiento(actualAbsX + dx, actualAbsY + dy, true);
          Serial.println("DONE"); 
        }
      } 
      else if (data.startsWith("M,")) {
        int coma1 = data.indexOf(',');
        int coma2 = data.indexOf(',', coma1 + 1);
        if (coma1 != -1 && coma2 != -1) {
          long dx = data.substring(coma1 + 1, coma2).toInt();
          long dy = data.substring(coma2 + 1).toInt();
          ejecutarMovimiento(actualAbsX + dx, actualAbsY + dy, false);
          Serial.println("DONE"); 
        }
      } 
      else if (data == "C") {
        ejecutarClick();
        Serial.println("DONE"); 
      }
      else if (data.startsWith("T,")) {
        String texto = data.substring(2);
        for(int i = 0; i < texto.length(); i++) {
          Serial.write(0xFC); delayMicroseconds(100);
          Serial.write((uint8_t)texto[i]);
          delay(random(5, 15)); // Tipeo a MUY alta velocidad
        }
        Serial.println("DONE");
      }
      else if (data.startsWith("K,")) {
        String tecla = data.substring(2);
        if (tecla == "ENTER") {
          Serial.write(0xFB); delayMicroseconds(100);
          Serial.write(1); // 1 = ENTER según el protocolo del 16u2
          delay(random(50, 100));
        }
        Serial.println("DONE");
      }
      else if (data.startsWith("S,")) {
        int coma1 = data.indexOf(',');
        if (coma1 != -1) {
          factorVelocidad = data.substring(coma1 + 1).toFloat();
          if (factorVelocidad <= 0.2) factorVelocidad = 0.2;
          if (factorVelocidad >= 4.0) factorVelocidad = 4.0;
          Serial.print("SPEED_SET:");
          Serial.println(factorVelocidad);
        }
      }
      else if (data.startsWith("P,")) {
        int coma1 = data.indexOf(',');
        if (coma1 != -1) {
          POLL = data.substring(coma1 + 1).toInt();
          if (POLL < 1) POLL = 1; 
          Serial.print("POLL_SET:");
          Serial.println(POLL);
        }
      }
      else if (data.startsWith("SW,")) {
        // Scroll Wheel: SW,<amount>  amount negativo = scroll arriba, positivo = abajo
        int coma1 = data.indexOf(',');
        if (coma1 != -1) {
          int amount = data.substring(coma1 + 1).toInt();
          // Clamp a rango int8_t
          if (amount >  10) amount =  10;
          if (amount < -10) amount = -10;
          // Protocolo: 0xFA = scroll wheel, luego el byte signed
          Serial.write(0xFA); delayMicroseconds(100);
          Serial.write((uint8_t)(int8_t)amount);
          delay(random(8, 18));  // Micro-pausa biomimética
          Serial.println("DONE");
        }
      }
      else if (data.startsWith("CFG,")) {
        int coma1 = data.indexOf(',');
        int coma2 = data.indexOf(',', coma1 + 1);
        int coma3 = data.indexOf(',', coma2 + 1);
        if (coma1 != -1 && coma2 != -1 && coma3 != -1) {
          int phase = data.substring(coma1 + 1, coma2).toInt();
          String param = data.substring(coma2 + 1, coma3);
          float val = data.substring(coma3 + 1).toFloat();

          extern float g_G1, g_W1, g_V1, g_G2, g_W2, g_V2, g_G3, g_V3, g_PauseProb, g_PauseMin, g_PauseMax;

          if (phase == 1) {
            if (param == "G") g_G1 = val;
            else if (param == "W") g_W1 = val;
            else if (param == "V") g_V1 = val;
            else if (param == "P") g_PauseProb = val;
            else if (param == "PMIN") g_PauseMin = val;
            else if (param == "PMAX") g_PauseMax = val;
          } else if (phase == 2) {
            if (param == "G") g_G2 = val;
            else if (param == "W") g_W2 = val;
            else if (param == "V") g_V2 = val;
          } else if (phase == 3) {
            if (param == "G") g_G3 = val;
            else if (param == "V") g_V3 = val;
          }

          // Guardar configuración completa en EEPROM permanentemente
          int addr = 2;
          EEPROM.put(addr, g_G1); addr += sizeof(float);
          EEPROM.put(addr, g_W1); addr += sizeof(float);
          EEPROM.put(addr, g_V1); addr += sizeof(float);
          EEPROM.put(addr, g_G2); addr += sizeof(float);
          EEPROM.put(addr, g_W2); addr += sizeof(float);
          EEPROM.put(addr, g_V2); addr += sizeof(float);
          EEPROM.put(addr, g_G3); addr += sizeof(float);
          EEPROM.put(addr, g_V3); addr += sizeof(float);
          EEPROM.put(addr, g_PauseProb); addr += sizeof(float);
          EEPROM.put(addr, g_PauseMin); addr += sizeof(float);
          EEPROM.put(addr, g_PauseMax); addr += sizeof(float);
          EEPROM.write(1, 0xB4); // Magic byte actualizado a 0xB4

          Serial.print("CFG_SET:");
          Serial.print(phase); Serial.print(",");
          Serial.print(param); Serial.print(",");
          Serial.println(val);
        }
      }
    }
  }
}

void ejecutarClick() {
  int duracionClick = random(MIN_CLICK_DUR, MAX_CLICK_DUR + 1);
  Serial.write(0xFD); delayMicroseconds(100); 
  Serial.write(1);    delayMicroseconds(100); 
  Serial.write((uint8_t)duracionClick);       
}

// Variables globales de inercia para que el momentum se mantenga entre fases (curvas suaves, sin esquinas)
float g_vX = 0, g_vY = 0;
float g_wX = 0, g_wY = 0;

void ejecutarMovimiento(long tx, long ty, bool conClick) {
  float distTotal = sqrt(pow(tx - actualAbsX, 2) + pow(ty - actualAbsY, 2));
  if (distTotal < 2.0 && !conClick) return;

  float distMult = 1.0;
  if (distTotal < 150.0) {
    distMult = 0.15 + (distTotal / 150.0) * 0.85; 
  }

  // Reiniciar inercia al comenzar un nuevo movimiento desde cero
  g_vX = 0; g_vY = 0; g_wX = 0; g_wY = 0;

  // LOGICA PROPORCIONAL: Objetivo fantasma para crear una curva inicial
  long ghostX = tx; long ghostY = ty;
  if (distTotal > 15.0) {
    // DESVÍO MODERADO: Reducimos el error al 15% con un tope de 40px 
    // para que no se aleje demasiado del objetivo ("no baile por toda la pantalla").
    long maxError = distTotal * 0.15; 
    if (maxError < 10) maxError = 10;  
    if (maxError > 40) maxError = 40; 
    
    long errorX = random(5, maxError + 1) * (random(0, 2) == 0 ? 1 : -1);
    long errorY = random(5, maxError + 1) * (random(0, 2) == 0 ? 1 : -1);
    ghostX = tx + errorX;
    ghostY = ty + errorY;
  }

  bool hayAsentamiento = false;
  long preX = tx; long preY = ty;
  
  if (conClick) {
    hayAsentamiento = (random(100) < 60);
    if (hayAsentamiento) {
      preX = tx + random(1, 4) * (random(0, 2) == 0 ? 1 : -1);
      preY = ty + random(1, 4) * (random(0, 2) == 0 ? 1 : -1);
    }
  }

  if (distTotal > 15.0) {
    moverWind(ghostX, ghostY, 1, distMult);
    // Pausa aleatoria simulando que el humano duda o se da cuenta del error
    if (random(100) < g_PauseProb) {
      // Uso de g_PauseMin y g_PauseMax
      delay(random((long)g_PauseMin, (long)g_PauseMax + 1)); 
      // Al hacer una pausa larga, la mano pierde todo su impulso, así que borramos la inercia
      g_vX = 0; g_vY = 0;
      g_wX = 0; g_wY = 0;
    }
  }

  moverWind(preX, preY, 2, distMult);

  if (hayAsentamiento && (actualAbsX != tx || actualAbsY != ty)) {
    delay(random(15, 35) / factorVelocidad); 
    moverWind(tx, ty, 3, distMult);
  } else if (actualAbsX != tx || actualAbsY != ty) {
    moverWind(tx, ty, 3, distMult);
  }

  if (conClick) {
    ejecutarClick();
  }

  // SINCRONIZACIÓN OS-PYTHON:
  // Obliga al Mega a esperar que Windows procese el USB y dibuje el cursor
  // antes de enviar el "DONE" al script de Python.
  delay(80); 
}

void moverWind(long tx, long ty, int fase, float distMult) {
  float current_G, current_W, current_VMAX, umbral;
  
  if (fase == 1) {       
    current_G = g_G1 * factorVelocidad * distMult; 
    current_VMAX = g_V1 * factorVelocidad * distMult; 
    current_W = g_W1;  
    umbral = 30.0;    // Sale de Fase 1 a 30px
  } else if (fase == 2) { 
    current_G = g_G2 * factorVelocidad * distMult; 
    current_VMAX = g_V2 * factorVelocidad * distMult; 
    current_W = g_W2;  
    umbral = 5.0;     // Sale de Fase 2 muy cerca del blanco
  } else {                
    current_G = 0.0;  
    current_VMAX = g_V3 * factorVelocidad;  
    current_W = 0.0; 
    umbral = 0.0; 
  }

  unsigned long startMillis = millis();

  while (actualAbsX != tx || actualAbsY != ty) {
    // TIMEOUT DE SEGURIDAD (10 segundos)
    if (millis() - startMillis > 10000) {
      Serial.println("ERROR_TIMEOUT");
      break; 
    }

    float dist = sqrt(pow(tx - actualAbsX, 2) + pow(ty - actualAbsY, 2));

    // EARLY EXIT PARA CURVAS FLUIDAS: 
    // Si no estamos en la fase de aterrizaje (Fase 3), no nos detenemos en seco en la coordenada.
    // Simplemente pasamos cerca (umbral) y salimos de la función manteniendo TODO el momentum 
    // global (g_vX, g_vY). Esto crea curvas parabólicas en lugar de esquinas afiladas.
    if (fase != 3 && dist <= umbral) {
      return; 
    }

    float dynamic_VMAX = current_VMAX;
    if (dist < dynamic_VMAX * 1.5) {
      dynamic_VMAX = dist / 1.5;
      if (dynamic_VMAX < 3.0) dynamic_VMAX = 3.0; 
    }

    if (dist > umbral && fase != 3) {
      float active_W = current_W;
      // APAGADO DE VIENTO:
      // Cuando estamos por llegar al punto falso (Fase 1) a menos de 80px, 
      // bajamos el viento para estabilizar la llegada antes de la pausa.
      if (fase == 1 && dist < 80.0) {
        active_W = 0.2;
      }

      // Viento Ondulatorio (inercia del viento de 0.95 para ondas medianas/largas)
      g_wX = (g_wX * 0.95) + (random(-100, 101) / 100.0) * active_W;
      g_wY = (g_wY * 0.95) + (random(-100, 101) / 100.0) * active_W;
      
      // Inercia de movimiento
      g_vX *= 0.85; 
      g_vY *= 0.85;
      
      g_vX += g_wX + current_G * (tx - actualAbsX) / dist;
      g_vY += g_wY + current_G * (ty - actualAbsY) / dist;
    } else {
      g_wX = 0; g_wY = 0; 
      float fuerzaIman = (fase == 3) ? g_G3 : 0.40;
      fuerzaIman *= factorVelocidad;
      
      g_vX = (tx - actualAbsX) * fuerzaIman; 
      g_vY = (ty - actualAbsY) * fuerzaIman;
    }

    float vMag = sqrt(g_vX * g_vX + g_vY * g_vY);
    if (vMag > dynamic_VMAX) {
      g_vX = (g_vX / vMag) * dynamic_VMAX;
      g_vY = (g_vY / vMag) * dynamic_VMAX;
    }

    int sX = round(g_vX);
    int sY = round(g_vY);

    // Evitar integer overflow en 16u2 (límite de int8_t)
    if (sX > 127) sX = 127;
    if (sX < -127) sX = -127;
    if (sY > 127) sY = 127;
    if (sY < -127) sY = -127;

    if (sX == 0 && sY == 0 && (actualAbsX != tx || actualAbsY != ty)) {
       sX = (tx > actualAbsX) ? 1 : ((tx < actualAbsX) ? -1 : 0);
       sY = (ty > actualAbsY) ? 1 : ((ty < actualAbsY) ? -1 : 0);
    }

    Serial.write(0xFE); delayMicroseconds(100);
    Serial.write((uint8_t)sX); delayMicroseconds(100);
    Serial.write((uint8_t)sY);

    actualAbsX += sX;
    actualAbsY += sY;
    
    delay(POLL);
  }
}