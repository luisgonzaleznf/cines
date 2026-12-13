package app

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/avisos"
	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestMCPAlertDemo(t *testing.T) {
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
	reply, err := cs.CallTool(ctx, &mcp.CallToolParams{Name: "create_alert", Arguments: map[string]any{
		"hora": "08:00", "estrenos": true, "confirmar": true,
	}})
	if err != nil || reply.IsError {
		t.Fatal(reply, err)
	}
	data, err := json.Marshal(reply.StructuredContent)
	var out alertResult
	if err != nil || json.Unmarshal(data, &out) != nil || !out.Demo || out.Installed || out.Undo != "" ||
		out.At != "08:00" || out.Quiet != "22:00-08:00" || !out.Releases || strings.Contains(string(data), a.Store.Dir) {
		t.Fatal(string(data), err)
	}
	for _, args := range []map[string]any{
		{"hora": "08:00", "confirmar": "true"},
		{"hora": "08:00", "ruta": "/tmp/otro"},
		{"hora": "22:00"},
		{"hora": "09:00 --estrenos"},
		{"hora": "09:00", "silencio": "00:00-00:00"},
	} {
		reply, err := cs.CallTool(ctx, &mcp.CallToolParams{Name: "create_alert", Arguments: args})
		if err == nil && !reply.IsError {
			t.Fatal("se aceptaron argumentos inválidos", args)
		}
	}
	if entries, err := os.ReadDir(a.Store.Dir); err != nil || len(entries) != 0 {
		t.Fatal(entries, err)
	}
}

func TestAlertConfirmation(t *testing.T) {
	ctx := t.Context()
	a := App{Store: perfil.Store{Dir: t.TempDir()}}
	in := alertInput{At: "10:30", Quiet: "21:30-09:00", Releases: true}
	calls := 0
	install := func(_ context.Context, s avisos.Schedule, profile string) error {
		calls++
		if profile != a.Store.Dir || s.At != in.At || s.Quiet != in.Quiet || !s.Releases {
			t.Fatal(profile, s)
		}
		if calls > 1 {
			return errors.New("fallo privado " + profile)
		}
		return nil
	}
	out, err := a.createAlert(ctx, in, install)
	if err != nil || out.Installed || out.Demo || out.Undo != "" || calls != 0 {
		t.Fatal(out, err)
	}
	in.Confirm = true
	if _, err := a.createAlert(ctx, in, install); err == nil || calls != 0 {
		t.Fatal("se aceptó un perfil vacío")
	}
	path := filepath.Join(a.Store.Dir, "watchlist.csv")
	cfg := perfil.Config{Place: planes.Place{City: "Madrid"}, Export: path}
	if err := a.Store.Write("config.json", cfg); err != nil {
		t.Fatal(err)
	}
	if _, err := a.createAlert(ctx, in, install); err == nil || strings.Contains(err.Error(), a.Store.Dir) || calls != 0 {
		t.Fatal("exportación ausente", err)
	}
	if err := os.WriteFile(path, []byte("Name,Year\nConfidencial,2024\n"), 0600); err != nil {
		t.Fatal(err)
	}
	out, err = a.createAlert(ctx, in, install)
	if err != nil || !out.Installed || out.Undo != "cines avisos pausar" || calls != 1 {
		t.Fatal(out, err)
	}
	out, err = a.createAlert(ctx, in, install)
	if err == nil || strings.Contains(err.Error(), a.Store.Dir) || out.Installed || calls != 2 {
		t.Fatal(out, err)
	}
}
