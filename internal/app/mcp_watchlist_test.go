package app

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/mugar123/cines/internal/perfil"
)

func TestWatchlistPage(t *testing.T) {
	a := App{Store: perfil.Store{Dir: t.TempDir()}}
	path := filepath.Join(a.Store.Dir, "watchlist.csv")
	if err := a.Store.Write("config.json", perfil.Config{Export: path}); err != nil {
		t.Fatal(err)
	}
	csv := "Name,Year,Letterboxd URI\nÓrbita,2023,privado\nOtra,2020,privado\nMi órbita,,privado\n"
	if err := os.WriteFile(path, []byte(csv), 0600); err != nil {
		t.Fatal(err)
	}
	one := 1
	q := watchlistInput{Title: "ORBITA", Limit: &one}
	page, err := a.watchlistPage(q)
	if err != nil || page.Total != 2 || !page.More || len(page.Films) != 1 || page.Films[0] != (watchlistFilm{"Órbita", 2023}) {
		t.Fatal(page, err)
	}
	data, err := json.Marshal(page)
	if err != nil || strings.Contains(string(data), "privado") || strings.Contains(string(data), path) {
		t.Fatal(string(data), err)
	}
	q.Start = 1
	page, err = a.watchlistPage(q)
	if err != nil || page.More || len(page.Films) != 1 || page.Films[0] != (watchlistFilm{"Mi órbita", 0}) {
		t.Fatal(page, err)
	}
	page, err = a.watchlistPage(watchlistInput{Title: "inexistente"})
	if err != nil || page.Total != 0 || page.More || page.Films == nil || page.Limit != 20 {
		t.Fatal(page, err)
	}
	for _, n := range []int{0, -1, 101} {
		if _, err := a.watchlistPage(watchlistInput{Limit: &n}); err == nil {
			t.Fatal(n)
		}
	}
}

func TestWatchlistSafeErrors(t *testing.T) {
	a := App{Store: perfil.Store{Dir: t.TempDir()}}
	check := func(want string) {
		t.Helper()
		_, err := a.watchlistPage(watchlistInput{})
		if err == nil || !strings.Contains(err.Error(), want) || strings.Contains(err.Error(), a.Store.Dir) {
			t.Fatal(err)
		}
	}
	check("no hay una exportación")
	if err := a.Store.Write("config.json", perfil.Config{Export: a.Store.Dir}); err != nil {
		t.Fatal(err)
	}
	check("aún no contiene")
	if err := os.WriteFile(filepath.Join(a.Store.Dir, "watchlist.csv"), []byte("Name,Year\nSecreto,error\n"), 0600); err != nil {
		t.Fatal(err)
	}
	check("no se pudo leer la exportación")
	if err := os.WriteFile(filepath.Join(a.Store.Dir, "config.json"), []byte("{"), 0600); err != nil {
		t.Fatal(err)
	}
	check("no se pudo leer el perfil")
}
