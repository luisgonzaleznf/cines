package cartelera

import (
	"encoding/json"
	"testing"
)

func TestSanitizeAndNormalize(t *testing.T) {
	var f filmData
	if err := json.Unmarshal([]byte(`{"titulo":"Película\u001b","duracion":"108","fecha_estreno":"2026-10-12"}`), &f); err != nil {
		t.Fatal(err)
	}
	for _, url := range []string{"http://www.carteleracines.es/tickets/x", "https://www.carteleracines.es@otro.invalid/tickets/x", "data:text/plain,x"} {
		s := f.session(slot{URL: url})
		if s.Title != "Película" || s.Minutes != 108 || s.Year != 2026 || s.URL != "" {
			t.Fatal(s)
		}
	}
	good := "https://www.carteleracines.es/tickets/click/x"
	if f.session(slot{URL: good}).URL != good {
		t.Fatal("enlace oficial eliminado")
	}
}
