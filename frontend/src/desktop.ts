// Ponte com a aplicação do Windows (desktop/preload.js). No browser normal
// não existe e "desktop" fica undefined.
type Desktop = {
  setCompact: (compact: boolean) => void;
  hide: () => void;
  setState: (state: string) => void;
  orbEnabled: (value?: boolean) => Promise<boolean>;
};

export const desktop = (window as Window & { jarvisDesktop?: Desktop })
  .jarvisDesktop;
