import { useLayoutEffect, useRef } from "react";

export default function WorkspaceDialog({ children, busy, onDismiss, ...labels }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog.showModal?.();
    return () => dialog.close?.();
  }, []);
  return <dialog ref={ref} className="workspace-dialog" {...labels}
    onCancel={event => {
      event.preventDefault();
      if (!busy) onDismiss();
    }}>
    {children}
  </dialog>;
}
