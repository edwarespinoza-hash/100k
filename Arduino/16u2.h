#include <HID-Project.h>

// ==========================================================
// PUENTE USB CDC -> HID (VERSIÓN VALIDADA Y ESTABLE)
// ==========================================================
int estado = 0; 
int8_t moverX = 0;
uint8_t botonTemp = 0; // Guarda qué botón presionar

void setup() {
  Serial.begin(115200);   
  Serial1.begin(115200);  
  Mouse.begin();
  Keyboard.begin();
}

void loop() {
  // Puente PC -> Mega (Passthrough para Comandos desde Python)
  while (Serial.available()) Serial1.write(Serial.read());

  // Puente Mega -> Mouse (Procesa la data del C++)
  while (Serial1.available()) {
    uint8_t b = Serial1.read();
    
    if (estado == 0) {
      if (b == 0xFE) estado = 1;      // Comando de Movimiento
      else if (b == 0xFD) estado = 3; // Comando de Clic (Nuevo Protocolo)
      else if (b == 0xFC) estado = 5; // Comando de Escribir Carácter
      else if (b == 0xFB) estado = 6; // Comando de Tecla Especial
      else if (b == 0xFA) estado = 7; // Comando de Scroll Wheel
      else Serial.write(b);           // Cualquier otra cosa (como "DONE\n") va al PC
    }
    else if (estado == 1) { 
      moverX = (int8_t)b; 
      estado = 2; 
    }
    else if (estado == 2) { 
      // El 16u2 manda la señal física al OS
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
    else if (estado == 5) {
      // Escribir un carácter ASCII
      Keyboard.write((char)b);
      estado = 0;
    }
    else if (estado == 6) {
      // Teclas especiales
      if (b == 1) Keyboard.write(KEY_ENTER);
      // Puedes añadir más teclas aquí si lo necesitas
      estado = 0;
    }
    else if (estado == 7) {
      // Scroll Wheel: el byte es int8_t (-127..127), negativo=arriba, positivo=abajo
      Mouse.move(0, 0, (int8_t)b);
      estado = 0;
    }
  }
}