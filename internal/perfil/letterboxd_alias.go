package perfil

import (
	"fmt"
	"strconv"
	"strings"

	"github.com/mugar123/cines/internal/planes"
)

// Only a trailing parenthesized year is a qualifier. A number in the title
// itself (e.g. "Blade Runner 2049") has no special meaning.
func splitYear(s string) (string, int) {
	s = strings.TrimSpace(s)
	if i := strings.LastIndex(s, " ("); i > 0 {
		raw, ok := strings.CutSuffix(s[i+2:], ")")
		if ok && len(raw) == 4 {
			if year, err := strconv.Atoi(raw); err == nil && year >= 1800 && year <= 3000 {
				return strings.TrimSpace(s[:i]), year
			}
		}
	}
	return s, 0
}

// AliasKey keeps existing unqualified config keys and leaves parentheses
// around years so they cannot collide with numbers that belong to a title.
func AliasKey(source string) string {
	name, year := splitYear(source)
	key := planes.Key(name)
	if year > 0 {
		return fmt.Sprintf("%s (%d)", key, year)
	}
	return key
}

func parseAlias(target string) (planes.Film, error) {
	target = strings.TrimSpace(target)
	prefix, raw, found := strings.Cut(target, ":")
	if found && strings.EqualFold(strings.TrimSpace(prefix), "cartelera") {
		id, err := strconv.Atoi(raw)
		if err != nil || id <= 0 || strings.HasPrefix(raw, "+") {
			return planes.Film{}, fmt.Errorf("usa cartelera: seguido de un identificador numérico positivo")
		}
		return planes.Film{CarteleraID: id}, nil
	}
	name, year := splitYear(target)
	if planes.Key(name) == "" {
		return planes.Film{}, fmt.Errorf("falta el título de la equivalencia")
	}
	return planes.Film{Name: name, Year: year}, nil
}

func ValidateAlias(target string) error {
	_, err := parseAlias(target)
	return err
}

func applyAliases(films []planes.Film, aliases map[string]string) error {
	if len(aliases) == 0 {
		return nil
	}
	count := make(map[string]int)
	for _, f := range films {
		count[planes.Key(f.Name)]++
	}
	for i, f := range films {
		key := planes.Key(f.Name)
		target := aliases[fmt.Sprintf("%s (%d)", key, f.Year)]
		if target == "" && count[key] == 1 {
			target = aliases[key]
		}
		if target == "" {
			continue
		}
		alt, err := parseAlias(target)
		if err != nil {
			return err
		}
		if alt.CarteleraID != 0 {
			films[i].CarteleraID = alt.CarteleraID
			continue
		}
		alt.ExportName, alt.ExportYear = f.Name, f.Year
		if alt.Year == 0 {
			alt.Year = f.Year
		}
		films[i] = alt
	}
	return nil
}
