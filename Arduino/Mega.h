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
// ==========================================================

void setup() {
  Serial.begin(115200);
  pinMode(13, OUTPUT);
  randomSeed(analogRead(0));
  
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
          int dx = data.substring(coma1 + 1, coma2).toInt();
          int dy = data.substring(coma2 + 1).toInt();
          ejecutarMovimiento(actualAbsX + dx, actualAbsY + dy, true);
          Serial.println("DONE"); 
        }
      } 
      else if (data.startsWith("M,")) {
        int coma1 = data.indexOf(',');
        int coma2 = data.indexOf(',', coma1 + 1);
        if (coma1 != -1 && coma2 != -1) {
          int dx = data.substring(coma1 + 1, coma2).toInt();
          int dy = data.substring(coma2 + 1).toInt();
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
    }
  }
}

void ejecutarClick() {
  int duracionClick = random(MIN_CLICK_DUR, MAX_CLICK_DUR + 1);
  Serial.write(0xFD); delayMicroseconds(100); 
  Serial.write(1);    delayMicroseconds(100); 
  Serial.write((uint8_t)duracionClick);       
}

void ejecutarMovimiento(int tx, int ty, bool conClick) {
  float distTotal = sqrt(pow(tx - actualAbsX, 2) + pow(ty - actualAbsY, 2));
  if (distTotal < 2.0 && !conClick) return;

  float distMult = 1.0;
  if (distTotal < 150.0) {
    distMult = 0.15 + (distTotal / 150.0) * 0.85; 
  }

  // LOGICA PROPORCIONAL: El error es dinámico según la distancia
  int ghostX = tx; int ghostY = ty;
  if (distTotal > 15.0) {
    int maxError = distTotal * 0.15; // 15% de error
    if (maxError < 3) maxError = 3;  // Mínimo desvío
    if (maxError > 20) maxError = 20; // Tope máximo para no enloquecer en cruces largos
    
    int errorX = random(2, maxError + 1) * (random(0, 2) == 0 ? 1 : -1);
    int errorY = random(2, maxError + 1) * (random(0, 2) == 0 ? 1 : -1);
    ghostX = tx + errorX;
    ghostY = ty + errorY;
  }

  bool hayAsentamiento = false;
  int preX = tx; int preY = ty;
  
  if (conClick) {
    hayAsentamiento = (random(100) < 60);
    if (hayAsentamiento) {
      preX = tx + random(1, 4) * (random(0, 2) == 0 ? 1 : -1);
      preY = ty + random(1, 4) * (random(0, 2) == 0 ? 1 : -1);
    }
  }

  if (distTotal > 15.0) {
    moverWind(ghostX, ghostY, 1, distMult);
    delay(random(25, 55) / factorVelocidad); 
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

void moverWind(int tx, int ty, int fase, float distMult) {
  float vX = 0, vY = 0; 
  float wX = 0, wY = 0;
  
  float current_G, current_W, current_VMAX, umbral;
  
  if (fase == 1) {       
    current_G = 12.0 * factorVelocidad * distMult; 
    current_VMAX = 20.0 * factorVelocidad * distMult; 
    current_W = 1.0;  // <-- VIENTO REDUCIDO de 2.5 a 1.0 para evitar derrapes
    umbral = 15.0;
  } else if (fase == 2) { 
    current_G = 8.0 * factorVelocidad * distMult;  
    current_VMAX = 7.0 * factorVelocidad * distMult;  
    current_W = 0.3;  // <-- VIENTO REDUCIDO de 0.5 a 0.3
    umbral = 5.0;
  } else {                
    current_G = 0.0;  
    current_VMAX = 1.5 * factorVelocidad;  
    current_W = 0.0; 
    umbral = 0.0; 
  }

  while (actualAbsX != tx || actualAbsY != ty) {
    float dist = sqrt(pow(tx - actualAbsX, 2) + pow(ty - actualAbsY, 2));

    if (dist > umbral && fase != 3) {
      wX = (wX * 0.9) + (random(-100, 101) / 100.0) * current_W;
      wY = (wY * 0.9) + (random(-100, 101) / 100.0) * current_W;
      
      vX *= 0.85; 
      vY *= 0.85;
      
      vX += wX + current_G * (tx - actualAbsX) / dist;
      vY += wY + current_G * (ty - actualAbsY) / dist;
    } else {
      wX = 0; wY = 0; 
      float fuerzaIman = (fase == 3) ? 0.15 : 0.40;
      fuerzaIman *= factorVelocidad;
      
      vX = (tx - actualAbsX) * fuerzaIman; 
      vY = (ty - actualAbsY) * fuerzaIman;
    }

    float vMag = sqrt(vX * vX + vY * vY);
    if (vMag > current_VMAX) {
      vX = (vX / vMag) * current_VMAX;
      vY = (vY / vMag) * current_VMAX;
    }

    int sX = round(vX);
    int sY = round(vY);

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