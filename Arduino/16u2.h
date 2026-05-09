#include <HID-Project.h>

int estado = 0; 
int8_t moverX = 0;
uint8_t botonTemp = 0; // Guarda qué botón presionar

void setup() {
  Serial.begin(115200);   
  Serial1.begin(115200);  
  Mouse.begin();
}

void loop() {
  // Puente PC -> Mega
  while (Serial.available()) Serial1.write(Serial.read());

  // Puente Mega -> Mouse
  while (Serial1.available()) {
    uint8_t b = Serial1.read();
    
    if (estado == 0) {
      if (b == 0xFE) estado = 1;      // Comando de Movimiento
      else if (b == 0xFD) estado = 3; // Comando de Clic (Nuevo Protocolo)
      else Serial.write(b);           
    }
    else if (estado == 1) { 
      moverX = (int8_t)b; 
      estado = 2; 
    }
    else if (estado == 2) { 
      Mouse.move(moverX, (int8_t)b); 
      estado = 0; 
    }
    else if (estado == 3) {
      // Recibe qué botón presionar (1 = Izquierdo, 2 = Derecho)
      botonTemp = b;
      estado = 4;
    }
    else if (estado == 4) {
      // Recibe la duración exacta del clic en milisegundos
      if (botonTemp == 1) { 
        Mouse.press(MOUSE_LEFT); 
        delay(b); 
        Mouse.release(MOUSE_LEFT); 
      }
      else if (botonTemp == 2) { 
        Mouse.press(MOUSE_RIGHT); 
        delay(b); 
        Mouse.release(MOUSE_RIGHT); 
      }
      estado = 0;
    }
  }
}