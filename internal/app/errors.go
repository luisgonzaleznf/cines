package app

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"

	"github.com/mugar123/cines/internal/cartelera"
)

type usageError struct{ error }

func usageErrorf(format string, args ...any) error {
	return usageError{fmt.Errorf(format, args...)}
}

// WriteError keeps diagnostics separate from query results and MCP traffic.
func WriteError(w io.Writer, err error) int {
	code, status := "internal", 1
	var usage usageError
	switch {
	case errors.Is(err, context.Canceled):
		code, status = "cancelled", 130
	case errors.As(err, &usage):
		code, status = "usage", 2
	case errors.Is(err, cartelera.ErrSchema):
		code, status = "api_changed", 7
	case errors.Is(err, context.DeadlineExceeded), errors.Is(err, cartelera.ErrUpstream):
		code, status = "upstream", 5
	}
	_ = json.NewEncoder(w).Encode(map[string]any{"error": map[string]string{"code": code, "message": err.Error()}})
	return status
}
