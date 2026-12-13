package app

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestPlansMCP(t *testing.T) {
	ctx := t.Context()
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	st, ct := mcp.NewInMemoryTransports()
	srv, err := a.Server().Connect(ctx, st, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer srv.Close()
	cs, err := mcp.NewClient(&mcp.Implementation{Name: "test", Version: "0"}, nil).Connect(ctx, ct, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer cs.Close()
	call := func(name string, args map[string]any) planResult {
		t.Helper()
		reply, err := cs.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
		if err != nil || reply.IsError {
			t.Fatal(reply, err)
		}
		data, err := json.Marshal(reply.StructuredContent)
		if err != nil {
			t.Fatal(err)
		}
		var result planResult
		if err = json.Unmarshal(data, &result); err != nil {
			t.Fatal(err)
		}
		return result
	}
	// The IMAX session is not the first one chronologically or by distance.
	p := call("plan_movie", map[string]any{"formato_preferido": "VOSE,IMAX", "limite": 1})
	if p.Found != 4 || len(p.Sessions) != 1 || p.Sessions[0].CinemaID != 2 || !strings.Contains(p.Recommendation, "Mirador") {
		t.Fatal(p)
	}
	s := p.Sessions[0]
	if s.Preferred == nil || !*s.Preferred || s.Out != nil || s.Back != nil || s.Leave != "" || s.Return != "" || s.End == "" {
		t.Fatal(s)
	}
	p = call("plan_movie", map[string]any{"formato_preferido": "4DX,IMAX"})
	if len(p.Sessions) != 3 || p.Sessions[0].Preferred == nil || *p.Sessions[0].Preferred || p.Sessions[0].CinemaID != 1 {
		t.Fatal(p)
	}
	p = call("compare_sessions", map[string]any{"cines": []int{2}, "peliculas": []int{10, 11}, "ida": 0, "vuelta": 12, "max_ida_min": 0, "max_vuelta_min": 12, "criterio": "regreso"})
	if p.Found != 2 || len(p.Sessions) != 2 || p.Sessions[0].ID != 10 || p.Sessions[1].ID != 11 {
		t.Fatal(p)
	}
	d := p.Sessions[1].Delta
	if d == nil || d.Start != 35 || d.Return == nil || *d.Return != 19 || d.Travel == nil || *d.Travel != 0 || p.Sessions[0].Out == nil || *p.Sessions[0].Out != 0 {
		t.Fatal(p)
	}
	p = call("compare_sessions", map[string]any{"peliculas": []int{10}, "criterio": "inicio"})
	if p.Found != 3 || len(p.Sessions) != 3 || p.Sessions[1].Delta.KM != 1.6 || p.Sessions[1].Delta.Travel != nil || p.Sessions[1].Delta.Return != nil {
		t.Fatal(p)
	}
}

func TestRankTripsAndTimeOffsets(t *testing.T) {
	raw := planes.Result{Notices: []string{"Cobertura parcial"}, Sessions: []planes.Session{
		{ID: 1, Out: 11, Back: 1, Start: "2026-03-28T19:00:00+01:00"},
		{ID: 2, Out: 1, Back: 16, Start: "2026-03-28T20:00:00+01:00"},
		{ID: 3, Out: 10, Back: 15, Start: "2026-03-28T21:00:00+01:00", Return: "2026-03-29T01:55:00+01:00"},
		{ID: 4, Out: 2, Back: 8, Start: "2026-03-28T22:00:00+01:00", Return: "2026-03-29T03:05:00+02:00"},
	}}
	in := planInput{Query: planes.Query{Mode: "pie"}, MaxOut: new(10), MaxBack: new(15), Criterion: "trayecto"}
	res := in.rank(raw, nil, 1, false)
	if res.Found != 2 || len(res.Sessions) != 1 || res.Sessions[0].ID != 4 || res.Notices[0] != "Cobertura parcial" {
		t.Fatal(res)
	}
	in.Criterion = "regreso"
	res = in.rank(raw, nil, 2, true)
	d := res.Sessions[1].Delta
	if res.Sessions[0].ID != 3 || *d.Return != 10 || *d.Travel != -15 || d.End != nil {
		t.Fatal(res)
	}
	raw.Sessions[2].Return = ""
	res = in.rank(raw, nil, 2, true)
	if res.Sessions[0].ID != 4 || res.Sessions[1].Delta.Return != nil {
		t.Fatal(res)
	}
}

func TestPlanValidationAndEmpty(t *testing.T) {
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	for _, in := range []planInput{
		{Limit: new(0)}, {Limit: new(101)}, {MaxBack: new(1)}, {MaxOut: new(0)}, {Back: new(10), MaxBack: new(-1)},
		{Criterion: "precio"}, {Criterion: "trayecto", Out: new(10)}, {Criterion: "regreso"}, {Preferred: "8D"},
		{Films: []int{-1}}, {Cinemas: []int{1, 0}},
	} {
		if _, err := a.plan(t.Context(), in, false); err == nil {
			t.Errorf("se aceptó una consulta no válida: %+v", in)
		}
	}
	res, err := a.plan(t.Context(), planInput{Back: new(20), MaxBack: new(19)}, false)
	if err != nil || res.Sessions == nil || len(res.Sessions) != 0 || res.Found != 0 || res.Recommendation != "" {
		t.Fatal(res, err)
	}
}
