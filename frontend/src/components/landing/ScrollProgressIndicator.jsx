export default function ScrollProgressIndicator({
  activeChapter = 0,
  onSelectChapter,
}) {
  const chapters = [
    { id: 'hero', label: '01 Walkthrough' },
    { id: 'selection', label: '02 Select Hostel' },
    { id: 'academics', label: '03 Campus Highlights' },
  ];

  return (
    <aside className="cin-progress-tracker" aria-label="Page Progress">
      {chapters.map((ch, idx) => {
        const isActive = activeChapter === idx;
        return (
          <button
            key={ch.id}
            type="button"
            className={`cin-progress-node ${isActive ? 'active' : ''}`}
            onClick={() => onSelectChapter(ch.id)}
            aria-label={`Jump to section: ${ch.label}`}
            aria-current={isActive ? 'step' : undefined}
          >
            <div className="cin-progress-bullet" />
            <span className="cin-progress-label">{ch.label}</span>
          </button>
        );
      })}
    </aside>
  );
}
