import { Box, Button, Container, List, ListItemButton, ListItemText, Typography } from "@mui/material";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useApp } from "../context";
import { serif } from "../theme";
import { Analytics, Dashboard, ML, Monitoring } from "./insights";
import { Articles, Audit, Countries, Settings, Sources, Users } from "./manage";
import { ConfirmProvider } from "./shared";

const PAGES = [["", "Dashboard", Dashboard], ["users", "Users", Users], ["articles", "Articles", Articles], ["sources", "News sources", Sources],
  ["countries", "Countries", Countries], ["ml", "Machine learning", ML], ["analytics", "Analytics", Analytics],
  ["monitoring", "System monitoring", Monitoring], ["audit", "Audit logs", Audit], ["settings", "Settings", Settings]];

export default function Admin() {
  const { user, logout } = useApp();
  const location = useLocation();
  const navigate = useNavigate();
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  // Convenience only: the API enforces the role on every request.
  if (user.role !== "admin") return <Container sx={{ py: 6 }}><Typography variant="h2">Administrator access required</Typography><Link className="textlink" to="/">Back to the news</Link></Container>;
  return (
    <ConfirmProvider>
      <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" }, minHeight: "100vh" }}>
        <Box component="nav" sx={{ width: { md: 220 }, flex: "none", borderRight: { md: 1 }, borderBottom: { xs: 1, md: 0 }, borderColor: { xs: "divider", md: "divider" } }}>
          <Typography component={Link} to="/" sx={{ display: "block", fontFamily: serif, fontWeight: 800, fontSize: 22, p: 2 }}>The NewsGlobe</Typography>
          <List dense sx={{ display: { xs: "flex", md: "block" }, overflowX: "auto" }}>
            {PAGES.map(([path, label]) => (
              <ListItemButton key={label} component={NavLink} to={`/admin/${path}`} end sx={{ flex: "none", borderLeft: "3px solid transparent", "&.active": { borderColor: "primary.main", bgcolor: "action.selected" } }}>
                <ListItemText primary={label} sx={{ whiteSpace: "nowrap" }} />
              </ListItemButton>
            ))}
          </List>
        </Box>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Box component="header" sx={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 2, px: 3, py: 1, borderBottom: 1, borderColor: "divider" }}>
            <Typography variant="body2">{user.name} ({user.email})</Typography>
            <Button size="small" variant="outlined" onClick={() => logout().then(() => navigate("/login"))}>Sign out</Button>
          </Box>
          <Box component="main" sx={{ p: { xs: 2, md: 3 } }}>
            <Routes>
              {PAGES.map(([path, label, Page]) => <Route key={label} path={path} element={<Page />} />)}
              <Route path="*" element={<Navigate to="/admin" replace />} />
            </Routes>
          </Box>
        </Box>
      </Box>
    </ConfirmProvider>
  );
}
