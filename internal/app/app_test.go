package app

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestCLIAndMCP(t *testing.T) {
	ctx := t.Context()
	home := t.TempDir()
	t.Setenv("CINES_HOME", home)
	path := filepath.Join(home, "watchlist.csv")
	if err := os.WriteFile(path, []byte("Name,Year\nThe Last Orbit,2026\nConfidencial,2024\n"), 0600); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := Run(ctx, []string{"letterboxd", "vincular", path}, &out); err != nil {
		t.Fatal(err)
	}
	out.Reset()
	if err := Run(ctx, []string{"pendientes", "--demo", "--vose", "--formato", "IMAX", "--json", "--margen", "0"}, &out); err != nil {
		t.Fatal(err)
	}
	var cli planes.Result
	if err := json.Unmarshal(out.Bytes(), &cli); err != nil || len(cli.Sessions) != 1 || cli.Extra != 0 {
		t.Fatal(out.String(), err)
	}
	a := App{Demo: true, Store: perfil.Store{Dir: home}}
	st, ct := mcp.NewInMemoryTransports()
	srv, err := a.Server().Connect(ctx, st, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer srv.Close()
	client := mcp.NewClient(&mcp.Implementation{Name: "test", Version: "0"}, nil)
	cs, err := client.Connect(ctx, ct, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer cs.Close()
	tools, err := cs.ListTools(ctx, nil)
	if err != nil || len(tools.Tools) != 11 {
		t.Fatal(tools, err)
	}
	wantTools := map[string]bool{
		"cines_cerca": true, "buscar_sesiones": true, "get_movie": true, "get_cinema": true,
		"get_releases": true, "get_watchlist": true, "plan_movie": true, "compare_sessions": true,
		"get_ticket_link": true, "get_prices": true, "create_alert": false,
	}
	for _, tool := range tools.Tools {
		if readOnly, ok := wantTools[tool.Name]; !ok || tool.Annotations == nil || tool.Annotations.ReadOnlyHint != readOnly {
			t.Fatal(tool)
		}
		delete(wantTools, tool.Name)
	}
	reply, err := cs.CallTool(ctx, &mcp.CallToolParams{Name: "buscar_sesiones", Arguments: map[string]any{"pendientes": true, "formato": "VOSE,IMAX", "margen": 0}})
	if err != nil || reply.IsError {
		t.Fatal(reply, err)
	}
	data, _ := json.Marshal(reply.StructuredContent)
	if strings.Contains(string(data), home) || strings.Contains(string(data), "Confidencial") {
		t.Fatal("filtración de datos privados")
	}
	var result planes.Result
	if err = json.Unmarshal(data, &result); err != nil || len(result.Sessions) != 1 || result.Sessions[0] != cli.Sessions[0] {
		t.Fatal(string(data), err)
	}
	if err = Run(ctx, []string{"letterboxd", "desvincular"}, &out); err != nil {
		t.Fatal(err)
	}
	if _, err = os.Stat(path); err != nil {
		t.Fatal("se eliminó el CSV original")
	}
	reply, err = cs.CallTool(ctx, &mcp.CallToolParams{Name: "buscar_sesiones", Arguments: map[string]any{"pendientes": true}})
	if err != nil || !reply.IsError {
		t.Fatal("se pudo seguir usando la lista desvinculada")
	}
}

func TestCLIRejectsWrongParameters(t *testing.T) {
	t.Setenv("CINES_HOME", t.TempDir())
	for _, args := range [][]string{{"buscar"}, {"cerca"}, {"cartelera", "--demo", "--agenda"}, {"hoy", "--demo", "--desde", "26:00"}, {"config", "set", "coords", "NaN,0"}, {"alertas", "--demo"}} {
		var out bytes.Buffer
		if err := Run(t.Context(), args, &out); err == nil {
			t.Fatal(args)
		}
	}
}
