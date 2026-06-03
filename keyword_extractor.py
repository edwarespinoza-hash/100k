# -*- coding: utf-8 -*-
"""
keyword_extractor.py — Motor de Extracción de Keywords y Constructor de Payload
================================================================================
Resuelve la 'Asimetría de Nombres' entre bookies para generar un
search_keyword de EQUIPO COMPLETO que permita localizar el evento en Pinnacle.
"""

import re
import hashlib
import string
from difflib import SequenceMatcher
from typing import Optional


# ── Stop words deportivas (ignoradas en el fallback por tokens) ───────────────
STOP_WORDS: set[str] = {
    "de", "la", "el", "los", "las", "del", "al", "en", "y", "e",
    "fc", "cd", "cf", "ac", "sc", "rc", "sk", "bk", "fk",
    "club", "basket", "basketball", "football", "futbol", "futsal",
    "women", "ladies", "girls", "men", "femenino", "(w)", "w", "masculino",
    "u16", "u17", "u18", "u19", "u20", "u21", "u23",
    "esports", "reserves", "ii", "iii", "b", "a",
    "sports", "sport", "athletic", "atletico", "atletica", "atlético",
    "municipal", "deportivo", "universidad", "city", "united", "real"
}

# Separadores que dividen equipos en los nombres de evento
_SEP_RE = re.compile(r"\s*[-—⇄/|]+\s*")


class KeywordExtractor:
    """
    Extrae el nombre COMPLETO del equipo común entre dos eventos,
    aunque estén invertidos o usen separadores distintos.

    Algoritmo principal:
        1. Dividir cada evento por su separador → [Equipo A, Equipo B]
        2. Comparar los 4 pares (A×C, A×D, B×C, B×D) con SequenceMatcher
        3. Elegir el par con mayor similitud (soporta asimetría invertida)
        4. Devolver el nombre más largo del par ganador (más específico)

    Fallback (similitud < SIMILARITY_THRESHOLD):
        Intersección de tokens individuales, devuelve la palabra más larga.
    """

    SIMILARITY_THRESHOLD = 0.5

    def __init__(self, extra_stop_words: Optional[set[str]] = None):
        self._stop = STOP_WORDS | (extra_stop_words or set())

    # ── Dividir evento en hasta 2 equipos ─────────────────────────────────────
    def _split_teams(self, event_name: str) -> list[str]:
        parts = _SEP_RE.split(event_name)
        return [p.strip() for p in parts if p.strip()][:2]

    # ── Similitud normalizada (token-sort) ───────────────────────────────────
    def _normalize_team(self, team: str) -> str:
        """
        Normaliza un nombre de equipo para comparación simétrica:
        minúsculas, sin puntuación, sin stop-words, palabras ordenadas.
        Ej: 'Santeros de Aguada' -> 'aguada santeros'
            'Aguada Santeros'    -> 'aguada santeros'
        """
        s = team.lower()
        s = s.translate(str.maketrans("", "", string.punctuation))
        s = re.sub(r"[^\w\s]", " ", s)
        words = sorted(
            w for w in s.split()
            if w not in self._stop and len(w) >= 2
        )
        return " ".join(words)

    def _sim(self, a: str, b: str) -> float:
        na, nb = self._normalize_team(a), self._normalize_team(b)
        if not na or not nb:
            return 0.0
        return SequenceMatcher(None, na, nb).ratio()

    # ── Fallback: intersección de tokens individuales ─────────────────────────
    def _tokenize(self, event_name: str) -> set[str]:
        full = _SEP_RE.sub(" ", event_name).lower()
        full = full.translate(str.maketrans("", "", string.punctuation))
        full = re.sub(r"[^\w\s]", " ", full)
        full = re.sub(r"\s+", " ", full).strip()
        return {t for t in full.split() if t not in self._stop and len(t) >= 3}

    def _word_fallback(self, ev1: str, ev2: str) -> str:
        s1 = self._tokenize(ev1)
        s2 = self._tokenize(ev2)
        common = s1 & s2
        if common:
            return max(common, key=len)
        if s1:
            return max(s1, key=len)
        if s2:
            return max(s2, key=len)
        return "unknown"

    # ── Método principal ───────────────────────────────────────────────────────
    def extract(self, event_name_1: str, event_name_2: str) -> str:
        teams1 = self._split_teams(event_name_1)
        teams2 = self._split_teams(event_name_2)

        if not teams1 or not teams2:
            return self._word_fallback(event_name_1, event_name_2)

        best_score = -1.0
        best_t1, best_t2 = teams1[0], teams2[0]

        for t1 in teams1:
            for t2 in teams2:
                score = self._sim(t1, t2)
                if score > best_score:
                    best_score = score
                    best_t1, best_t2 = t1, t2

        if best_score < self.SIMILARITY_THRESHOLD:
            return self._word_fallback(event_name_1, event_name_2)

        # Devolver el nombre más largo del par, pero limpio de stopwords
        winner = max(best_t1, best_t2, key=len).strip()
        return self._clean_final_keyword(winner)

    def _clean_final_keyword(self, team: str) -> str:
        """Limpia el string final de stop words para asegurar que buscamos las palabras más únicas."""
        # Remover cosas entre paréntesis primero (ej. "(Women)")
        s = re.sub(r"\(.*?\)", "", team)
        # Separar y filtrar
        words = []
        for w in s.split():
            clean_w = re.sub(r"[^\w]", "", w.lower())
            if clean_w not in self._stop and len(clean_w) >= 2:
                # Quitar puntuación pero mantener capitalización
                clean_original = re.sub(r"[^\w]", "", w)
                words.append(clean_original)
        
        if not words:
            # Si filtramos todo (ej. era solo "FC Municipal"), devolvemos la palabra más larga original limpia
            words_raw = re.sub(r"[^\w\s]", "", team).split()
            if words_raw:
                return max(words_raw, key=len)
            return re.sub(r"[^\w\s]", "", team)

        # Si quedan varias palabras, ordenarlas por longitud descendente y devolver la más larga,
        # O devolver las dos más largas para evitar cosas demasiado abstractas.
        # En apuestas, la palabra más larga del equipo suele ser el diferenciador exacto (Pococi, Agropecuario).
        return max(words, key=len).strip()


# ── PayloadBuilder ────────────────────────────────────────────────────────────

def _parse_percent(raw: str) -> float:
    """Convierte '0.92%' → 0.92"""
    try:
        return float(raw.strip().replace("%", "").strip())
    except (ValueError, AttributeError):
        return 0.0


def _parse_odds(raw: str) -> float:
    """Convierte '2.10' → 2.10, acepta comas europeas"""
    try:
        return float(str(raw).replace(",", ".").strip())
    except (ValueError, AttributeError):
        return 0.0


def _stable_id(leg1_bookie: str, leg1_event: str, leg1_market: str, leg1_odds: float,
               leg2_bookie: str, leg2_market: str, leg2_odds: float) -> str:
    """ID determinístico: Prefijos de casas + Hash Numérico de 6 dígitos"""
    b1_pref = leg1_bookie[:2].upper() if leg1_bookie else "XX"
    b2_pref = leg2_bookie[:2].upper() if leg2_bookie else "XX"
    
    key = f"{leg1_bookie}|{leg1_event}|{leg1_market}|{leg1_odds}|{leg2_bookie}|{leg2_market}|{leg2_odds}"
    
    # Usar SHA-1 para asegurar consistencia determinística sin necesidad de almacenar registros,
    # convertido a un número de exactamente 6 dígitos.
    num_hash = int(hashlib.sha1(key.encode()).hexdigest(), 16) % 1000000
    return f"{b1_pref}-{b2_pref}-{num_hash:06d}"


_extractor = KeywordExtractor()


def build_payload(raw_item: dict, channel: str = "unknown") -> Optional[dict]:
    """
    Toma un objeto surebet crudo del pipeline de T-Money y retorna
    el Payload de Ejecución estandarizado.

    Args:
        raw_item: dict con claves 'header' y 'sections' (estructura T-Money).
        channel:  'live' | 'prematch'

    Returns:
        dict estandarizado o None si el item es inválido.
    """
    try:
        header   = raw_item.get("header", {})
        sections = raw_item.get("sections", [])

        if len(sections) < 2:
            return None

        s1, s2 = sections[0], sections[1]

        event_1 = s1.get("event_name", "")
        event_2 = s2.get("event_name", "")

        keyword = _extractor.extract(event_1, event_2)

        bookie_1 = s1.get("book_name", "").strip().lower()
        bookie_2 = s2.get("book_name", "").strip().lower()

        payload = {
            "id_oportunidad": _stable_id(
                bookie_1, event_1, s1.get("market", ""), _parse_odds(s1.get("odds", "0")),
                bookie_2, s2.get("market", ""), _parse_odds(s2.get("odds", "0"))
            ),
            "canal":           channel,
            "deporte":         header.get("sportName", ""),
            "profit_esperado": _parse_percent(header.get("percent", "0")),
            "tiempo":          header.get("time", ""),
            "leg_1": {
                "bookie":          bookie_1,
                "evento":          event_1,
                "liga":            s1.get("league_name", ""),
                "search_keyword":  keyword,
                "mercado":         s1.get("market", ""),
                "cuota":           _parse_odds(s1.get("odds", "0")),
                "direccion_cuota": "up"   if "up"   in (s1.get("arrowClass") or "") else
                                   "down" if "down" in (s1.get("arrowClass") or "") else "stable",
            },
            "leg_2": {
                "bookie":          bookie_2,
                "evento":          event_2,
                "liga":            s2.get("league_name", ""),
                "search_keyword":  keyword,
                "mercado":         s2.get("market", ""),
                "cuota":           _parse_odds(s2.get("odds", "0")),
                "direccion_cuota": "up"   if "up"   in (s2.get("arrowClass") or "") else
                                   "down" if "down" in (s2.get("arrowClass") or "") else "stable",
            },
        }
        return payload

    except Exception:
        return None


# ── Unit Tests ────────────────────────────────────────────────────────────────

def _run_tests():
    import json

    print("=" * 60)
    print("  KeywordExtractor — Unit Tests")
    print("=" * 60)

    ext = KeywordExtractor()

    # Test 1: Asimetría parcial (nombres truncados)
    kw = ext.extract("Aguada Santeros - Indio...", "Santeros de Aguada - M...")
    assert "santeros" in kw.lower() or "aguada" in kw.lower(), f"T1 FAIL: '{kw}'"
    print(f"  [ok] T1  Asimetría parcial         -> '{kw}'")

    # Test 2: Mismo equipo, leg_2 truncada
    kw = ext.extract("Chicago Cubs - Arizona...", "Chicago Cubs - Arizona Diamondbacks")
    assert "chicago cubs" in kw.lower() or "arizona" in kw.lower(), f"T2 FAIL: '{kw}'"
    print(f"  [ok] T2  Truncado en leg_2         -> '{kw}'")

    # Test 5: Asimetría INVERTIDA con separador ⇄
    kw = ext.extract("Chicago Cubs - Arizona Diamondbacks", "Arizona Diamondbacks ⇄ Chicago Cubs")
    assert kw in {"Chicago Cubs", "Arizona Diamondbacks"}, f"T5 FAIL: '{kw}'"
    print(f"  [ok] T5  Invertido (<=>)           -> '{kw}'")

    # Test 6: Caso real MLB (ciudad genérica vs nombre completo)
    kw = ext.extract("Toronto Blue Jays ⇄ Minnesota Twins", "Minnesota Twins - Toronto Blue Jays")
    assert kw in {"Minnesota Twins", "Toronto Blue Jays"}, f"T6 FAIL: '{kw}'"
    print(f"  [ok] T6  MLB asimétrico            -> '{kw}' (nombre completo, no solo ciudad)")

    # Test 3: Sin match claro → fallback por tokens (ambos equipos completos)
    kw = ext.extract("Atletico Madrid - Barcelona", "Fenerbahce - Galatasaray")
    assert kw in {"madrid", "barcelona"}, f"T3 FAIL (fallback): '{kw}'"
    print(f"  [ok] T3  Fallback tokens           -> '{kw}'")

    # Test 4: PayloadBuilder completo
    fake_item = {
        "header": {
            "percent": "0.40%", "percent_color": "green",
            "sportName": "Basketball", "time": "8 sec", "middle_value": "",
        },
        "sections": [
            {
                "book_name": "Betano", "event_name": "Santeros de Aguada - Mets de Guaynabo",
                "league_name": "Puerto Rico. BSN", "market": "Team1 Win",
                "odds": "2.25", "arrowClass": "iconsoon-arrow-up", "score": "",
            },
            {
                "book_name": "Pinnacle", "event_name": "Aguada Santeros - Indio...",
                "league_name": "Puerto Rico - Superior Nacional", "market": "AH2(0)",
                "odds": "1.81", "arrowClass": "iconsoon-arrow-down", "score": "",
            },
        ],
        "num": 1,
    }

    payload = build_payload(fake_item, channel="live")
    assert payload is not None,                    "T4 FAIL: payload is None"
    assert payload["leg_1"]["bookie"] == "betano",  "T4 FAIL: bookie_1"
    assert payload["leg_2"]["bookie"] == "pinnacle","T4 FAIL: bookie_2"
    assert payload["leg_1"]["cuota"] == 2.25,       "T4 FAIL: cuota_1"
    assert payload["leg_2"]["cuota"] == 1.81,       "T4 FAIL: cuota_2"
    assert payload["profit_esperado"] == 0.40,      "T4 FAIL: profit"
    kw = payload["leg_1"]["search_keyword"]
    assert "santeros" in kw.lower() or "aguada" in kw.lower(), f"T4 FAIL: keyword='{kw}'"
    print(f"  [ok] T4  PayloadBuilder completo   -> keyword='{kw}'")
    print()
    print(json.dumps(payload, indent=4, ensure_ascii=False))

    print()
    print("  Todos los tests pasaron [OK]")
    print("=" * 60)


if __name__ == "__main__":
    _run_tests()
