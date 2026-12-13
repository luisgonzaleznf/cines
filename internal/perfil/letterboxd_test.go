package perfil

import (
	"archive/zip"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

func export(t *testing.T, dir, name, title string) string {
	t.Helper()
	full := filepath.Join(dir, name)
	f, err := os.Create(full)
	if err != nil {
		t.Fatal(err)
	}
	z := zip.NewWriter(f)
	for item, body := range map[string]string{
		"watchlist.csv":       "\ufeffDate,Name,Year,Letterboxd URI\n2026-01-03,\"" + title + "\",2026,https://boxd.it/demo\n",
		"lists/watchlist.csv": "Name,Year\nNo incluir,2001\n",
		"../malicioso.txt":    "never extract",
		"reviews.csv":         "contenido privado",
	} {
		w, err := z.Create(item)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = w.Write([]byte(body)); err != nil {
			t.Fatal(err)
		}
	}
	if err = z.Close(); err != nil {
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	return full
}

func TestLinkRefreshAndIsolation(t *testing.T) {
	dir := t.TempDir()
	first := export(t, dir, "letterboxd-a.zip", "Un día, en casa")
	past := time.Now().Add(-time.Hour)
	if err := os.Chtimes(first, past, past); err != nil {
		t.Fatal(err)
	}
	before, err := Load(dir, nil)
	if err != nil || len(before.Films) != 1 || before.Films[0].Name != "Un día, en casa" {
		t.Fatal(before, err)
	}
	export(t, dir, "letterboxd-b.zip", "The Odyssey")
	after, err := Load(dir, map[string]string{"the odyssey": "La odisea"})
	if err != nil || len(after.Films) != 1 || after.Films[0].Name != "La odisea" {
		t.Fatal(after, err)
	}
	files, _ := os.ReadDir(dir)
	if len(files) != 2 {
		t.Fatalf("se extrajeron ficheros: %v", files)
	}
	err = os.WriteFile(filepath.Join(dir, "letterboxd-z.zip"), []byte("bad"), 0600)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := Load(dir, nil); err == nil {
		t.Fatal("ZIP inválido no detectado")
	}
}

func TestRejectInvalidFiles(t *testing.T) {
	for _, s := range []string{"", "Title,Year\na,2000", "Name,Year\na,xxx", "Name,Year,Review\na,2000,secret"} {
		if _, err := parseCSV(strings.NewReader(s), nil); err == nil {
			t.Fatal("aceptó CSV incorrecto")
		}
	}
}

func TestAlertDedupeAndLimits(t *testing.T) {
	store := Store{Dir: t.TempDir()}
	p := planes.Place{City: "Madrid", Radius: 10}
	for i, count := range []int{1, 1, 0} {
		r := planes.Result{Sessions: []planes.Session{{ID: 1, Film: "Privada"}, {ID: 1, Film: "Privada"}, {ID: 2, Film: "Más"}}}
		if err := store.Alerts(p, &r, false, 1); err != nil || len(r.Sessions) != count {
			t.Fatal(i, r, err)
		}
	}
	b, _ := os.ReadFile(filepath.Join(store.Dir, "alertas.json"))
	if strings.Contains(string(b), "Privada") || strings.Contains(string(b), "Madrid") {
		t.Fatal("datos privados en historial")
	}
}
