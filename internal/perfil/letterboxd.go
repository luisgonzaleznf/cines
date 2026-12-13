// Package perfil owns local preferences and the link to a Letterboxd export.
package perfil

import (
	"archive/zip"
	"bytes"
	"encoding/csv"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"

	"github.com/mugar123/cines/internal/planes"
)

const maxCSV = 12 << 20

var ErrNoExport = errors.New("no hay archivos letterboxd-*.zip ni watchlist.csv en la carpeta vinculada")

// Latest considers only a dedicated directory's top-level exports. A corrupt
// newer file must be reported rather than silently serving an old watchlist.
func Latest(path string) (string, error) {
	if path == "" {
		return "", fmt.Errorf("vincula tu exportación con cines letterboxd vincular RUTA")
	}
	info, err := os.Stat(path)
	if err != nil {
		return "", fmt.Errorf("no se pudo acceder a la exportación de Letterboxd")
	}
	if !info.IsDir() {
		if !info.Mode().IsRegular() {
			return "", fmt.Errorf("se requiere un ZIP o CSV normal")
		}
		return path, nil
	}
	entries, err := os.ReadDir(path)
	if err != nil {
		return "", fmt.Errorf("no se pudo leer la carpeta de exportaciones")
	}
	var choices []os.FileInfo
	for _, d := range entries {
		name := strings.ToLower(d.Name())
		if name != "watchlist.csv" && !(strings.HasPrefix(name, "letterboxd-") && strings.HasSuffix(name, ".zip")) {
			continue
		}
		f, err := d.Info()
		if err == nil && f.Mode().IsRegular() {
			choices = append(choices, f)
		}
	}
	if len(choices) == 0 {
		return "", ErrNoExport
	}
	sort.Slice(choices, func(i, j int) bool {
		if choices[i].ModTime().Equal(choices[j].ModTime()) {
			return choices[i].Name() > choices[j].Name()
		}
		return choices[i].ModTime().After(choices[j].ModTime())
	})
	return filepath.Join(path, choices[0].Name()), nil
}

func Load(path string, aliases map[string]string) (planes.Watchlist, error) {
	var list planes.Watchlist
	file, err := Latest(path)
	if err != nil {
		return list, err
	}
	f, err := os.Open(file)
	if err != nil {
		return list, fmt.Errorf("no se pudo abrir la exportación")
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return list, fmt.Errorf("no se pudo leer la exportación")
	}
	list.Updated = info.ModTime()
	var input io.Reader = f
	switch strings.ToLower(filepath.Ext(file)) {
	case ".zip":
		z, err := zip.NewReader(f, info.Size())
		if err != nil {
			return list, fmt.Errorf("ZIP de Letterboxd no válido")
		}
		var target *zip.File
		for _, entry := range z.File {
			name := strings.ToLower(entry.Name)
			top, sub, _ := strings.Cut(name, "/")
			if name != "watchlist.csv" && !(strings.HasPrefix(top, "letterboxd-") && sub == "watchlist.csv") {
				continue
			}
			if target != nil {
				return list, fmt.Errorf("más de un watchlist.csv en el ZIP")
			}
			target = entry
		}
		if target == nil {
			return list, fmt.Errorf("no hay watchlist.csv en el ZIP")
		}
		if target.UncompressedSize64 > maxCSV {
			return list, fmt.Errorf("watchlist.csv excede 12 MiB")
		}
		stream, err := target.Open()
		if err != nil {
			return list, fmt.Errorf("no se pudo leer watchlist.csv")
		}
		defer stream.Close()
		input = stream
	case ".csv":
	default:
		return list, fmt.Errorf("indica el ZIP de Letterboxd, watchlist.csv o una carpeta de exportaciones")
	}
	list.Films, err = parseCSV(input, aliases)
	return list, err
}

func parseCSV(input io.Reader, aliases map[string]string) ([]planes.Film, error) {
	b, err := io.ReadAll(io.LimitReader(input, maxCSV+1))
	if err != nil || len(b) > maxCSV {
		return nil, fmt.Errorf("watchlist.csv dañado o superior a 12 MiB")
	}
	r := csv.NewReader(bytes.NewReader(bytes.TrimPrefix(b, []byte{0xef, 0xbb, 0xbf})))
	header, err := r.Read()
	if err != nil {
		return nil, fmt.Errorf("falta la cabecera de watchlist.csv")
	}
	name, year := -1, -1
	for i, v := range header {
		switch strings.ToLower(strings.TrimSpace(v)) {
		case "name":
			name = i
		case "year":
			year = i
		case "review", "rating", "watched date":
			return nil, fmt.Errorf("elige watchlist.csv, no el diario ni las reseñas")
		}
	}
	if name == -1 || year == -1 {
		return nil, fmt.Errorf("watchlist.csv necesita las columnas Name y Year")
	}
	var result []planes.Film
	for row := 2; ; row++ {
		record, err := r.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, fmt.Errorf("fila %d no válida en watchlist.csv", row)
		}
		title := strings.TrimSpace(record[name])
		if title == "" {
			continue
		}
		y := 0
		if raw := strings.TrimSpace(record[year]); raw != "" {
			y, err = strconv.Atoi(raw)
			if err != nil || y < 1800 || y > 3000 {
				return nil, fmt.Errorf("año no válido en fila %d", row)
			}
		}
		result = append(result, planes.Film{Name: title, Year: y})
	}
	if err := applyAliases(result, aliases); err != nil {
		return nil, err
	}
	return result, nil
}
