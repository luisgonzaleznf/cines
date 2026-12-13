package perfil

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"

	"github.com/mugar123/cines/internal/planes"
)

type Config struct {
	Place   planes.Place      `json:"ubicacion"`
	Export  string            `json:"exportacion,omitempty"`
	Aliases map[string]string `json:"titulos_es,omitempty"`
}

type Store struct{ Dir string }

func NewStore() (Store, error) {
	if v := os.Getenv("CINES_HOME"); v != "" {
		return Store{v}, nil
	}
	p, err := os.UserConfigDir()
	if err != nil {
		return Store{}, err
	}
	return Store{filepath.Join(p, "cines")}, nil
}

func (s Store) Read(name string, value any) error {
	data, err := os.ReadFile(filepath.Join(s.Dir, name))
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil {
		return err
	}
	if err = json.Unmarshal(data, value); err != nil {
		return fmt.Errorf("%s no es JSON válido", name)
	}
	return nil
}

func (s Store) Config() (Config, error) {
	var cfg Config
	err := s.Read("config.json", &cfg)
	return cfg, err
}

func (s Store) Write(name string, value any) error {
	data, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	if err = os.MkdirAll(s.Dir, 0700); err != nil {
		return err
	}
	f, err := os.CreateTemp(s.Dir, ".cines-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.Write(append(data, '\n'))
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), filepath.Join(s.Dir, name))
}
