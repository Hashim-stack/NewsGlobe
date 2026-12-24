import { Box, Button, Container, IconButton, InputBase, Menu, MenuItem, Stack, Typography } from "@mui/material";
import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useApp } from "../context";
import { serif } from "../theme";
import { Flag, useFetch } from "./common";
import { useColorMode } from "../mode";

const Nav = ({ to, children }) => (
  <Button component={NavLink} to={to} end color="inherit" sx={{ borderBottom: "3px solid transparent", borderRadius: 0, "&.active": { borderColor: "primary.main" } }}>{children}</Button>
);

export default function Header() {
  const { user, logout } = useApp();
  const { mode, toggleMode } = useColorMode();
  const [cats, setCats] = useState(null);
  const [profile, setProfile] = useState(null);
  const [q, setQ] = useState("");
  const categories = useFetch("/categories");
  const navigate = useNavigate();
  const go = (path) => { setCats(null); setProfile(null); navigate(path); };
  const search = (e) => { e.preventDefault(); if (q.trim()) navigate(`/search?q=${encodeURIComponent(q.trim())}`); };
  return (
    <Box component="header" sx={{ borderBottom: 1, borderColor: "divider", bgcolor: "background.paper" }}>
      <Container maxWidth="lg">
        <Stack direction="row" sx={{ alignItems: "center", flexWrap: "wrap", gap: 1, py: 1.25 }}>
          <Typography component={Link} to="/" sx={{ fontFamily: serif, fontWeight: 800, fontSize: 28, mr: 2 }}>The NewsGlobe</Typography>
          <Stack direction="row" component="nav" sx={{ flexWrap: "wrap", flex: { md: 1 }, order: { xs: 1, md: 0 }, width: { xs: "100%", md: "auto" } }}>
            <Nav to="/">Home</Nav>
            <Nav to="/world">World</Nav>
            <Nav to="/countries">Countries</Nav>
            <Nav to="/compare">Compare</Nav>
            <Button color="inherit" onClick={(e) => setCats(e.currentTarget)} aria-haspopup="menu">Categories</Button>
            <Button component={NavLink} to="/country/palestine" color="inherit" startIcon={<Flag code="PS" size={13} />}
              sx={{ borderBottom: "3px solid transparent", borderRadius: 0, fontWeight: 700, "&.active": { borderColor: "primary.main" } }}>Free Palestine</Button>
          </Stack>
          <Box component="form" onSubmit={search} role="search" sx={{ border: 1, borderColor: "divider", px: 1 }}>
            <InputBase placeholder="Search news" value={q} onChange={(e) => setQ(e.target.value)} inputProps={{ "aria-label": "Search news" }} sx={{ width: 170 }} />
          </Box>
          <Button color="inherit" size="small" onClick={toggleMode}>{mode === "dark" ? "Light mode" : "Dark mode"}</Button>
          {user ? (
            <IconButton aria-label="Your account" onClick={(e) => setProfile(e.currentTarget)}
              sx={{ bgcolor: "primary.main", color: "primary.contrastText", width: 36, height: 36, fontSize: 15, "&:hover": { bgcolor: "primary.dark" } }}>
              {user.name.slice(0, 1).toUpperCase()}
            </IconButton>
          ) : <Button component={Link} to="/login" variant="outlined">Sign in</Button>}
        </Stack>
      </Container>
      <Menu anchorEl={cats} open={!!cats} onClose={() => setCats(null)}>
        {(categories.data || []).map((c) => <MenuItem key={c.slug} onClick={() => go(`/category/${c.slug}`)}>{c.name}</MenuItem>)}
      </Menu>
      <Menu anchorEl={profile} open={!!profile} onClose={() => setProfile(null)}>
        <MenuItem onClick={() => go("/saved")}>Saved stories</MenuItem>
        <MenuItem onClick={() => go("/profile")}>Profile and preferences</MenuItem>
        {user?.role === "admin" && <MenuItem onClick={() => go("/admin")}>Admin panel</MenuItem>}
        <MenuItem onClick={() => { setProfile(null); logout().then(() => navigate("/login")); }}>Sign out</MenuItem>
      </Menu>
    </Box>
  );
}
