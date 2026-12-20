import React from "react";
import { Chip } from "@mui/material";

const EVENT_COLORS: Record<string, { bg: string; fg: string }> = {
  rep: { bg: "#e6ecf7", fg: "#1d3354" },
  sjungning: { bg: "#f8edd1", fg: "#7c5812" },
  konsert: { bg: "#f8edd1", fg: "#7c5812" },
  fest: { bg: "#f7e2ea", fg: "#7c223c" },
  resa: { bg: "#dff1e8", fg: "#17593c" },
  alumnevent: { bg: "#dff1e8", fg: "#17593c" },
  ovrigt: { bg: "#ece7dc", fg: "#4c4a43" },
};

export const EventTypeChip: React.FC<{ name: string; slug: string }> = ({ name, slug }) => {
  const colors = EVENT_COLORS[slug] ?? EVENT_COLORS.ovrigt;
  return (
    <Chip
      size="small"
      label={name}
      sx={{
        bgcolor: colors.bg,
        color: colors.fg,
        fontWeight: 700,
        fontSize: 11,
      }}
    />
  );
};
