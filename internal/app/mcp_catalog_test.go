package app

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/mugar123/cines/internal/cartelera"
	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestCatalogMCP(t *testing.T) {
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	st, ct := mcp.NewInMemoryTransports()
	srv, err := a.Server().Connect(t.Context(), st, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer srv.Close()
	client, err := mcp.NewClient(&mcp.Implementation{Name: "demo", Version: "1"}, nil).Connect(t.Context(), ct, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer client.Close()
	for _, tc := range []struct {
		name string
		args map[string]any
		want string
	}{
		{"get_movie", map[string]any{"pelicula": "The Last Orbit", "anio": 2026}, `"duracion_min":108`},
		{"get_movie", map[string]any{"pelicula": "The Last Orbit", "anio": 2021}, ""},
		{"get_movie", map[string]any{"pelicula": "  "}, ""},
		{"get_cinema", map[string]any{"cine_id": 2}, `"sesiones_publicadas":2`},
		{"get_cinema", map[string]any{"cine": "alameda"}, `"Cine Alameda"`},
		{"get_cinema", map[string]any{"cine_id": 249}, `"cines":[]`},
		{"get_cinema", map[string]any{}, ""},
		{"get_releases", map[string]any{"fecha": "mañana", "dias": 2, "solo_proximos": true}, `"sesiones":6`},
		{"get_releases", map[string]any{"dias": 15}, ""},
		{"get_ticket_link", map[string]any{"pelicula": "La última órbita"}, `"estado":"varias_sesiones"`},
		{"get_ticket_link", map[string]any{"pelicula": "La última órbita", "hora": "20:30", "cine_id": 2}, `"estado":"sin_enlace"`},
		{"get_ticket_link", map[string]any{"pelicula": "La última órbita", "hora": "99:00"}, ""},
		{"get_ticket_link", map[string]any{"pelicula": "La última órbita", "cine_id": 2, "pelicula_id": 11}, `"estado":"sin_sesiones"`},
	} {
		got, err := client.CallTool(t.Context(), &mcp.CallToolParams{Name: tc.name, Arguments: tc.args})
		if err != nil {
			t.Fatal(err)
		}
		b, err := json.Marshal(got.StructuredContent)
		if err != nil || got.IsError != (tc.want == "") || !strings.Contains(string(b), tc.want) {
			t.Errorf("%s %v: got %s, error=%v %v", tc.name, tc.args, b, got.IsError, err)
		}
	}
}

func TestSelectTicket(t *testing.T) {
	const valid = "https://www.carteleracines.es/tickets/click/h/x/s/mcp/l/madrid/"
	data := planes.Result{Sessions: []planes.Session{{ID: 1, CinemaID: 1, URL: valid}, {ID: 1, CinemaID: 2, URL: "https://example.org/"}}}
	for id, want := range []string{"varias_sesiones", "disponible", "sin_enlace", "sin_sesiones"} {
		got := selectTicket(data, ticketInput{CinemaID: id})
		if got.Status != want || (got.URL == valid) != (id == 1) {
			t.Fatal(id, got)
		}
		for _, s := range got.Options {
			if s.URL != "" {
				t.Fatal("enlace en opciones", s)
			}
		}
	}
}

type releaseFixture struct{ cartelera.Demo }

func (releaseFixture) Releases(ctx context.Context, city, first, last string) ([]planes.Listing, error) {
	base := planes.Listing{FilmID: 10, CinemaID: 1, Title: "Estreno", Date: "2026-03-29", Hour: "12:00", Release: "2026-04-04"}
	early, far, summer, late, active := base, base, base, base, base
	early.Hour = "08:30"
	far.CinemaID = 2
	summer.Hour = "01:30"
	summer.Date = "2026-03-30"
	late.Date = "2026-03-31"
	active.FilmID = 11
	active.Release = "2026-03-24"
	return []planes.Listing{base, base, early, far, summer, late, active}, nil
}

func TestReleaseWindow(t *testing.T) {
	loc, _ := time.LoadLocation("Europe/Madrid")
	ar := catalogArea{catalog: releaseFixture{}, Nearby: planes.Nearby{Cinemas: []planes.Cinema{{ID: 1, City: "Madrid"}}}, Now: time.Date(2026, 3, 29, 9, 0, 0, 0, loc), Day: "2026-03-29"}
	r, err := ar.releaseWindow(t.Context(), 2, 20, true)
	if err != nil || r.Found != 1 || r.Films[0].Count != 2 || r.Films[0].First != "2026-03-29T12:00:00+02:00" || r.Films[0].Status != "proximo" {
		t.Fatal(r, err)
	}
	r, err = ar.releaseWindow(t.Context(), 2, 1, false)
	if err != nil || r.Found != 2 || len(r.Films) != 1 {
		t.Fatal(r, err)
	}
}
