package app

import (
	"strings"
	"testing"

	"github.com/mugar123/cines/internal/perfil"
)

func TestPriceFilters(t *testing.T) {
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	for _, q := range []priceInput{{Date: "2026-02-29"}, {Cinema: "!!"}, {Cinemas: []int{1, -2}}} {
		if _, err := a.prices(t.Context(), q); err == nil {
			t.Errorf("filtro no válido aceptado: %+v", q)
		}
	}
	q := priceInput{Date: "2027-01-03", Cinema: "MIRADÓR", Cinemas: []int{2}}
	got, err := a.prices(t.Context(), q)
	if err != nil || got.Date != q.Date || got.Currency != "EUR" || len(got.Prices) != 1 || got.Prices[0].ID != 2 || !strings.Contains(got.Prices[0].Conditions, "ficticia") {
		t.Fatal(got, err)
	}
	q.Cinemas = []int{1}
	got, err = a.prices(t.Context(), q)
	if err != nil || got.Prices == nil || len(got.Prices) != 0 {
		t.Fatal(got, err)
	}
}
