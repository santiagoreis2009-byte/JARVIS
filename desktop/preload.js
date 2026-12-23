const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("jarvisDesktop", {
  // interface
  setCompact: (compact) => ipcRenderer.send("ui:compact", compact),
  hide: () => ipcRenderer.send("ui:hide"),
  setState: (state) => ipcRenderer.send("ui:state", state),
  // lê (sem valor) ou muda se a orbe aparece no ecrã
  orbEnabled: (value) => ipcRenderer.invoke("ui:orb", value),
  // ecrã de arranque
  status: (action) => ipcRenderer.send(`status:${action}`),
  // orbe
  orb: (action) => ipcRenderer.send(`orb:${action}`),
  onState: (listener) =>
    ipcRenderer.on("orb:state", (_event, state) => listener(state)),
});
