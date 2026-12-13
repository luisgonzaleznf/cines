package cartelera

import (
	"context"
	"os"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

func TestLive(t *testing.T) {
	if os.Getenv("CINES_LIVE") != "1" {
		t.Skip("opt-in con CINES_LIVE=1")
	}
	ctx, cancel := context.WithTimeout(t.Context(), 40*time.Second)
	defer cancel()
	c, err := Connect(ctx)
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	p := planes.Place{City: "Madrid", Radius: 5}
	list, err := c.Nearby(ctx, p)
	if err != nil || len(list) == 0 {
		t.Fatalf("cercanía: %v, %d cines", err, len(list))
	}
	day := time.Now().In(p.Zone(list)).Format(time.DateOnly)
	shows, err := c.Listings(ctx, p.City, day, "", false)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("%d cines y %d sesiones locales antes de filtrar", len(list), len(shows))
	if len(shows) > 0 {
		t.Logf("muestra: %s (%d min) %s %s", shows[0].Title, shows[0].Minutes, shows[0].Hour, shows[0].Version)
		byFilm, err := c.Listings(ctx, p.City, day, shows[0].Title, false)
		if err != nil {
			t.Fatal(err)
		}
		t.Logf("por título: %d", len(byFilm))
	}
}
