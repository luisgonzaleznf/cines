package app

import (
	"bytes"
	"context"
	"encoding/json"
	"strings"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

func TestCLIAliases(t *testing.T) {
	t.Setenv("CINES_HOME", t.TempDir())
	const film = "La última órbita"
	run := func(t *testing.T, args ...string) string {
		t.Helper()
		ctx, cancel := context.WithTimeout(t.Context(), 5*time.Second)
		defer cancel()
		var out bytes.Buffer
		if err := Run(ctx, append(args, "--demo"), &out); err != nil {
			t.Fatalf("%v: %v", args, err)
		}
		return out.String()
	}

	t.Run("search", func(t *testing.T) {
		raw := run(t, "search", "Madrid", film, "-d", "tomorrow", "--after", "20:00", "--arrive-by", "23:30", "--vose", "--limit", "1")
		var r planes.Result
		if err := json.Unmarshal([]byte(raw), &r); err != nil || len(r.Sessions) != 1 || r.Sessions[0].Film != film || !strings.Contains(r.Sessions[0].Start, "T20:30:") {
			t.Fatal(raw, err)
		}
	})
	t.Run("cinemas", func(t *testing.T) {
		raw := run(t, "cinemas", "Madrid", "--radius", "1")
		var r planes.Nearby
		if err := json.Unmarshal([]byte(raw), &r); err != nil || len(r.Cinemas) != 1 || r.Cinemas[0].KM > 1 {
			t.Fatal(raw, err)
		}
	})
	t.Run("buscar", func(t *testing.T) {
		raw := run(t, "buscar", film, "--texto")
		if !strings.Contains(raw, film) || json.Valid([]byte(raw)) {
			t.Fatal(raw)
		}
	})
	t.Run("watch", func(t *testing.T) {
		raw := run(t, "watch", "Madrid", "--once")
		var event watchEvent
		if err := json.Unmarshal([]byte(raw), &event); err != nil || event.Event != "inicial" || strings.Count(raw, "\n") != 1 || !strings.HasSuffix(raw, "\n") {
			t.Fatal(raw, err)
		}
	})
	t.Run("open", func(t *testing.T) {
		raw := run(t, "open", "Madrid", film, "--time", "20:30", "--no-browser")
		var r struct {
			planes.Result
			Opened *bool `json:"abierto"`
		}
		if err := json.Unmarshal([]byte(raw), &r); err != nil || r.Opened == nil || *r.Opened || len(r.Sessions) != 1 || !strings.Contains(r.Sessions[0].Start, "T20:30:") {
			t.Fatal(raw, err)
		}
	})
}

func TestCLIInvalidFlagsKeepStdoutEmpty(t *testing.T) {
	t.Setenv("CINES_HOME", t.TempDir())
	for _, args := range [][]string{{"search", "Madrid", "--limit", "0", "--demo"}, {"search", "Madrid", "--badflag", "--demo"}, {"search", "Madrid", "--after", "27:35"}, {"open", "Madrid", "--browser", "--no-browser"}, {"watch", "Madrid", "--interval", "1s"}} {
		var out bytes.Buffer
		err := Run(t.Context(), args, &out)
		if err == nil || out.Len() != 0 {
			t.Fatalf("%v: err=%v stdout=%q", args, err, out.String())
		}
		if code := WriteError(&out, err); code != 2 || !json.Valid(out.Bytes()) || !strings.Contains(out.String(), `"code":"usage"`) {
			t.Errorf("%v: exit=%v error=%s", args, code, out.String())
		}
	}
}
