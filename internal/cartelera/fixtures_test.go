package cartelera

import (
	"context"
	"errors"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/mugar123/cines/internal/planes"
)

type fixture struct {
	tool     string
	response string
}

func (f fixture) Close() error { return nil }

func (f fixture) CallTool(_ context.Context, req *mcp.CallToolParams) (*mcp.CallToolResult, error) {
	if req.Name != f.tool {
		return nil, errors.New("herramienta inesperada")
	}
	return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: f.response}}}, nil
}

func TestBatchFixture(t *testing.T) {
	c := Client{fixture{"get_cartelera_localidad", `{"ok":true,"data":{"peliculas":[
 {"titulo":"Sin pases","cines":[ ]},
 {"id":5,"titulo":"Órbita","ano":"2025","duracion":92,"cines":{"alameda":{
 "id":12,"sesiones":[{"fecha":"2026-12-13","hora":"23:30:00","version":"VOSE"}]}}}
 ]}}`}}
	rows, err := c.Listings(t.Context(), "Villa", "2026-12-13", "", true)
	if err != nil || len(rows) != 1 {
		t.Fatalf("cartelera: %v, %v", rows, err)
	}
	s := rows[0]
	if s.CinemaID != 12 || s.FilmID != 5 || s.Year != 2025 || s.Minutes != 92 || s.Version != "VOSE" || s.Hour != "23:30:00" || s.Date != "2026-12-13" {
		t.Fatal(s)
	}
}

func TestTitleFixture(t *testing.T) {
	c := Client{fixture{"find_movie_showtimes", `{"ok":true,"data":{
 "pelicula":{"titulo":"Órbita","titulo_original":"The Orbit","duracion":"99"},
 "sesiones":[{"id_cine":12,"fecha":"2026-12-13","hora":"00:01:00"}]}}`}}
	for _, title := range []string{"orbita", "THE ORBIT", "Órbita 2", "Orbit", "..."} {
		rows, err := c.Listings(t.Context(), "Villa", "2026-12-13", title, false)
		if title == "orbita" || title == "THE ORBIT" {
			if err != nil || len(rows) != 1 || rows[0].CinemaID != 12 || rows[0].Minutes != 99 {
				t.Fatalf("%s: %v %v", title, rows, err)
			}
		} else if err == nil || len(rows) > 0 {
			t.Fatalf("coincidencia dudosa: %s", title)
		}
	}
}

func TestInvalidResponseIsNotAnEmptyBill(t *testing.T) {
	for _, body := range []string{
		`invalid`, `{"ok":false,"data":{"peliculas":[]}}`, `{"ok":true,"data":null}`, `{"ok":true,"data":{}}`,
		`{"ok":true,"data":{"peliculas":[{"cines":{"x":{"id":1,"sesiones":[{"id_cine":2}]}}}]}}`,
		`{"ok":true,"data":{"peliculas":[{"cines":[{"id":7}]}]}}`,
	} {
		c := Client{fixture{"get_cartelera_localidad", body}}
		if rows, err := c.Listings(t.Context(), "Villa", "2026-12-13", "", false); err == nil || len(rows) != 0 {
			t.Fatalf("se aceptó %s", body)
		}
	}
	c := Client{fixture{"get_cartelera_localidad", `{"ok":true,"data":{"peliculas":[]}}`}}
	if rows, err := c.Listings(t.Context(), "Villa", "2026-12-13", "", false); err != nil || len(rows) != 0 {
		t.Fatalf("sin sesiones: %v %v", rows, err)
	}
}

func TestNearbyFixture(t *testing.T) {
	c := Client{fixture{"find_nearby_cines", `{"ok":true,"data":[
 {"id":1,"nombre":"Alameda","localidad_nombre":"Villa","distancia_km":5,"codigo_postal":35001},
 {"id":2,"nombre":"Costa","localidad_nombre":"Villa","distancia_km":5.01},
 {"id":3,"nombre":"Sol","localidad_nombre":"Villa"},
 {"id":4,"nombre":"\t ","localidad_nombre":"Villa","distancia_km":0}
 ]}`}}
	cs, err := c.Nearby(t.Context(), planes.Place{City: "Villa", Radius: 5})
	if err != nil || len(cs) != 1 || cs[0].ID != 1 || cs[0].Postcode != "35001" {
		t.Fatalf("%v %v", cs, err)
	}
}
