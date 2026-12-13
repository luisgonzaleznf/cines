package avisos

import (
	"context"
	"encoding/xml"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestQuietHours(t *testing.T) {
	for _, tc := range []struct {
		quiet, at string
		blocked   bool
	}{
		{"22:00-08:00", "21:59", false}, {"22:00-08:00", "22:00", true},
		{"22:00-08:00", "00:00", true}, {"22:00-08:00", "07:59", true},
		{"22:00-08:00", "08:00", false}, {"13:00-16:00", "15:30", true},
		{"13:00-16:00", "16:00", false},
	} {
		s := Schedule{Quiet: tc.quiet, At: tc.at}
		now, _ := time.Parse("15:04", tc.at)
		got, err := s.IsQuiet(now)
		if err != nil || got != tc.blocked || (s.Validate() != nil) != tc.blocked {
			t.Fatal(tc, got, err)
		}
	}
	for _, s := range []Schedule{{At: "25:00", Quiet: "22:00-08:00"}, {At: "10:00", Quiet: "08:00-08:00"}, {At: "10:00", Quiet: "otro"}} {
		if s.Validate() == nil {
			t.Fatal(s)
		}
	}
}

func TestAgentOnlyUsesChosenProfile(t *testing.T) {
	t.Setenv("CINES_GOOGLE_TOKEN", "oculto")
	s := Schedule{At: "10:05", Quiet: "22:00-08:00", Releases: true}
	b, err := s.Plist("/apps/test & demo/cines", "/data/A < B")
	if err != nil {
		t.Fatal(err)
	}
	var plist struct {
		Args   []string `xml:"dict>array>string"`
		Values []string `xml:"dict>dict>string"`
		Times  []int    `xml:"dict>dict>integer"`
	}
	if err = xml.Unmarshal(b, &plist); err != nil {
		t.Fatal(err)
	}
	if len(plist.Args) != 8 || plist.Args[0] != "/apps/test & demo/cines" || plist.Args[7] != "--estrenos" || len(plist.Values) != 1 || plist.Values[0] != "/data/A < B" || strings.Contains(string(b), "oculto") {
		t.Fatal(string(b))
	}
	if len(plist.Times) != 2 || plist.Times[0] != 10 || plist.Times[1] != 5 {
		t.Fatal(plist.Times)
	}
}

func TestInstallAndPauseWithoutLaunchd(t *testing.T) {
	s := Schedule{At: "10:30", Quiet: "22:00-08:00"}
	b, err := s.Plist("/bin/cines", "/perfiles/a")
	if err != nil {
		t.Fatal(err)
	}
	var calls []string
	m := Manager{path: filepath.Join(t.TempDir(), "test.plist"), domain: "gui/1", run: func(_ context.Context, args ...string) error { calls = append(calls, args[0]); return nil }}
	ctx := t.Context()
	if err = m.Install(ctx, b); err != nil {
		t.Fatal(err)
	}
	if m.Install(ctx, b) == nil {
		t.Fatal("sobrescribe un agente existente")
	}
	state, err := m.Status(ctx)
	if err != nil || !strings.Contains(state, s.At) || !strings.Contains(state, s.Quiet) {
		t.Fatal(state, err)
	}
	if err = m.Pause(ctx); err != nil {
		t.Fatal(err)
	}
	if _, err = os.Stat(m.path); !os.IsNotExist(err) {
		t.Fatal(err)
	}
	if strings.Join(calls, ",") != "bootstrap,print,bootout" {
		t.Fatal(calls)
	}
	if err = os.WriteFile(m.path, []byte("ajeno"), 0600); err != nil {
		t.Fatal(err)
	}
	if m.Pause(ctx) == nil {
		t.Fatal("acepta un agente ajeno")
	}
	if data, _ := os.ReadFile(m.path); string(data) != "ajeno" {
		t.Fatal("modifica un archivo ajeno")
	}
}
func TestRollbackWhenInstallFails(t *testing.T) {
	m := Manager{path: filepath.Join(t.TempDir(), "agent.plist"), run: func(context.Context, ...string) error { return errors.New("sin permiso") }}
	if m.Install(t.Context(), []byte("test")) == nil {
		t.Fatal("no devolvió error")
	}
	if _, err := os.Stat(m.path); !os.IsNotExist(err) {
		t.Fatal("quedó una programación pendiente")
	}
}
