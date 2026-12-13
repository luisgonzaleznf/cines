package app

import (
	"context"
	"errors"
	"os"
	"path/filepath"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/avisos"
	"github.com/mugar123/cines/internal/perfil"
)

type alertInput struct {
	At       string `json:"hora" jsonschema:"Hora diaria del Mac en formato HH:MM."`
	Quiet    string `json:"silencio,omitempty" jsonschema:"Intervalo sin avisos HH:MM-HH:MM. Por defecto 22:00-08:00."`
	Releases bool   `json:"estrenos,omitempty" jsonschema:"Limita los pendientes a títulos marcados como estreno."`
	Confirm  bool   `json:"confirmar,omitempty" jsonschema:"Usa true solo tras la confirmación expresa del usuario para instalar el aviso."`
}

type alertResult struct {
	At        string `json:"hora"`
	Quiet     string `json:"silencio"`
	Releases  bool   `json:"estrenos"`
	Installed bool   `json:"instalada"`
	Demo      bool   `json:"demo"`
	Message   string `json:"mensaje"`
	Undo      string `json:"deshacer,omitempty"`
}

func (a App) registerAlert(srv *mcp.Server) {
	mcp.AddTool(srv, &mcp.Tool{
		Name:        "create_alert",
		Description: "Previsualiza un aviso diario de sesiones de tus pendientes de Letterboxd. Con confirmar=true instala en macOS una tarea que consultará la cartelera con la ubicación guardada y enviará avisos locales. No reemplaza avisos existentes. En demo solo previsualiza.",
		Annotations: &mcp.ToolAnnotations{
			ReadOnlyHint:    false,
			DestructiveHint: new(bool),
			IdempotentHint:  true,
			OpenWorldHint:   new(true),
		},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, in alertInput) (*mcp.CallToolResult, alertResult, error) {
		out, err := a.createAlert(ctx, in, installLocalAlert)
		return nil, out, err
	})
}

func (a App) createAlert(ctx context.Context, in alertInput, install func(context.Context, avisos.Schedule, string) error) (alertResult, error) {
	s := avisos.Schedule{At: in.At, Quiet: in.Quiet, Releases: in.Releases}
	if s.Quiet == "" {
		s.Quiet = "22:00-08:00"
	}
	if err := s.Validate(); err != nil {
		return alertResult{}, err
	}
	out := alertResult{At: s.At, Quiet: s.Quiet, Releases: s.Releases, Demo: a.Demo}
	if a.Demo || !in.Confirm {
		out.Message = "Vista previa sin cambios. Para instalar en macOS, confirma con confirmar=true fuera del modo demo."
		return out, nil
	}
	if a.Store.Dir == "" {
		return alertResult{}, errors.New("configura el perfil local de CINES")
	}
	cfg, err := a.Store.Config()
	if err != nil || cfg.Place.Validate() != nil {
		return alertResult{}, errors.New("configura una ubicación local con cines config set ciudad o coords")
	}
	if _, err := perfil.Load(cfg.Export, cfg.Aliases); err != nil {
		return alertResult{}, errors.New("vincula una exportación válida con cines letterboxd vincular")
	}
	if err := install(ctx, s, a.Store.Dir); err != nil {
		return alertResult{}, errors.New("no se pudo instalar el aviso diario en macOS. Comprueba cines avisos estado y, si ya existe uno, usa cines avisos pausar antes de cambiarlo")
	}
	out.Installed = true
	out.Message = "Aviso diario instalado en el Mac."
	out.Undo = "cines avisos pausar"
	return out, nil
}

func installLocalAlert(ctx context.Context, s avisos.Schedule, profile string) error {
	m, err := avisos.Local()
	if err != nil {
		return err
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir, err := filepath.Abs(profile)
	if err != nil {
		return err
	}
	body, err := s.Plist(exe, dir)
	if err != nil {
		return err
	}
	return m.Install(ctx, body)
}
