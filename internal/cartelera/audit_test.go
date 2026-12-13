package cartelera

import (
	"context"
	"os"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

// TestCobertura mide la coherencia entre los dos listados públicos. No usa
// preferencias, coordenadas ni títulos de la persona que ejecuta la prueba.
func TestCobertura(t *testing.T) {
	if os.Getenv("CINES_AUDIT") != "1" {
		t.Skip("auditoría opcional con CINES_AUDIT=1")
	}
	ctx, cancel := context.WithTimeout(t.Context(), 90*time.Second)
	defer cancel()
	client, err := Connect(ctx)
	if err != nil {
		t.Fatal(err)
	}
	defer client.Close()

	now := time.Now()
	t.Logf("Consulta UTC %s. Radio de 5 km y hasta 50 cines.", now.UTC().Format(time.RFC3339))
	for _, city := range []string{"Madrid", "Barcelona", "Valladolid", "Medina del Campo", "Las Palmas de Gran Canaria"} {
		t.Run(city, func(t *testing.T) {
			place := planes.Place{City: city, Radius: 5}
			cinemaList, err := client.Nearby(ctx, place)
			if err != nil {
				t.Fatal(err)
			}
			ids := make(map[int]bool)
			for _, cinema := range cinemaList {
				ids[cinema.ID] = true
			}
			zone := place.Zone(cinemaList)
			day := now.In(zone).Format(time.DateOnly)
			rows, err := client.Listings(ctx, city, day, "", false)
			if err != nil {
				t.Fatal(err)
			}
			matched := make(map[int]bool)
			var total, version, duration, tickets int
			for _, s := range rows {
				if s.Date != day || !ids[s.CinemaID] {
					continue
				}
				matched[s.CinemaID] = true
				total++
				if s.Version != "" {
					version++
				}
				if s.Minutes > 0 {
					duration++
				}
				if s.URL != "" {
					tickets++
				}
			}
			t.Logf("%s · %s · %s · cercanos=%d con_sesiones=%d sesiones=%d versión=%d duración=%d enlace=%d", city, day, zone, len(ids), len(matched), total, version, duration, tickets)
			if len(rows) > 0 && len(ids) > 0 && total == 0 {
				t.Error("hay cines y cartelera, pero ninguna sesión coincide con los identificadores cercanos y la fecha elegida")
			}
		})
		if ctx.Err() != nil {
			break
		}
	}
}
