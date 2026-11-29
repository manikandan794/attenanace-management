import boysImg from '../../assets/cinematic/boys_residence.jpg';
import girlsImg from '../../assets/cinematic/girls_residence.jpg';

export default function HostelSelectionCards({ onSelectHostel }) {
  const hostels = [
    {
      id: 'boys',
      title: 'Boys Hostel',
      subtitle: "Men's Residence Compound",
      tag: 'Secure Collegiate Living',
      image: boysImg,
      amenities: ['AI Face Recognition', 'High-Speed Wi-Fi', 'Study Lounges', 'Nutritional Dining', '24/7 Security'],
      ctaText: 'Enter Boys Residence',
    },
    {
      id: 'girls',
      title: 'Girls Hostel',
      subtitle: "Women's Residence Compound",
      tag: 'Protected Campus Community',
      image: girlsImg,
      amenities: ['AI Face Recognition', 'Dedicated Warden Support', 'Landscaped Courtyard', 'Automated Dining', 'Access Control'],
      ctaText: 'Enter Girls Residence',
    },
  ];

  return (
    <div className="cin-hostel-deck" role="region" aria-label="Hostel Selection Cards">
      {hostels.map((item) => (
        <article
          key={item.id}
          className="cin-hostel-card"
          tabIndex={0}
          role="button"
          onClick={() => onSelectHostel(item.id)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              onSelectHostel(item.id);
            }
          }}
          aria-label={`Select ${item.title} - ${item.subtitle}`}
        >
          <div className="cin-hostel-media-wrap">
            <img src={item.image} alt={`${item.title} — ${item.subtitle}`} className="cin-hostel-media-img" />
            <div className="cin-hostel-tag">
              <span className="cin-hostel-tag-dot" aria-hidden="true">&#10003;</span>
              <span>{item.tag}</span>
            </div>
          </div>

          <div className="cin-hostel-card-content">
            <h3 className="cin-hostel-name">{item.title}</h3>
            <div className="cin-hostel-alias">{item.subtitle}</div>

            <div className="cin-hostel-amenities">
              {item.amenities.map((am) => (
                <span key={am} className="cin-amenity-chip">
                  {am}
                </span>
              ))}
            </div>

            <button
              type="button"
              className="cin-hostel-enter-btn"
              onClick={(e) => {
                e.stopPropagation();
                onSelectHostel(item.id);
              }}
            >
              <span>{item.ctaText}</span>
              <span aria-hidden="true">&rarr;</span>
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
