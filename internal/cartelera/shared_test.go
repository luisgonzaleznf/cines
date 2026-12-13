package cartelera

import (
	"context"
	"errors"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"testing"
	"time"
)

func TestMovieMetadata(t *testing.T) {
	s := Client{fixture{"get_movie_details", `{"ok":true,"data":{"id":12,"titulo":"Una noche","titulo_original":"A Night","sinopsis":"<p>Texto &amp; texto</p>","actores_texto":"Alba","directores_texto":"Carmen","duracion":"99","fecha_estreno":"2026-05-01","calificacion":12}}`}}
	m, err := s.Movie(t.Context(), "A Night")
	if err != nil || m.ID != 12 || m.Summary != "Texto & texto" || m.Directors != "Carmen" || m.Age != "12" || m.Year != 2026 || m.Minutes != 99 {
		t.Fatal(m, err)
	}
	if _, err = s.Movie(t.Context(), "Una noche más"); err == nil {
		t.Fatal("se aceptó una ficha aproximada")
	}
}

type countingSession struct {
	calls, closed int
	fail          bool
}

func (s *countingSession) Close() error { s.closed++; return nil }
func (s *countingSession) CallTool(_ context.Context, p *mcp.CallToolParams) (*mcp.CallToolResult, error) {
	s.calls++
	if s.fail {
		return nil, errors.New("fallo")
	}
	return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: `{"ok":true,"data":[]}`}}}, nil
}
func TestSharedQueries(t *testing.T) {
	ctx := t.Context()
	remote := &countingSession{}
	opens := 0
	now := time.Now()
	s := &sharedSession{open: func(context.Context) (session, error) { opens++; return remote, nil }, now: func() time.Time { return now }}
	q := &mcp.CallToolParams{Name: "test", Arguments: map[string]string{"city": "Bilbao"}}
	run := func() {
		t.Helper()
		if _, err := s.CallTool(ctx, q); err != nil {
			t.Fatal(err)
		}
	}
	run()
	run()
	if remote.calls != 1 || opens != 1 {
		t.Fatal("petición duplicada")
	}
	q.Arguments = map[string]string{"city": "Vigo"}
	run()
	now = now.Add(30 * time.Second)
	run()
	if remote.calls != 3 || opens != 1 {
		t.Fatal("caché sin separar o caducar")
	}
	q.Name = "otra"
	remote.fail = true
	if _, err := s.CallTool(ctx, q); err == nil {
		t.Fatal("se ocultó el fallo")
	}
	remote.fail = false
	run()
	if err := s.Close(); err != nil || opens != 2 || remote.closed != 2 || s.replies != nil {
		t.Fatal("falló la recuperación o el cierre")
	}
}
