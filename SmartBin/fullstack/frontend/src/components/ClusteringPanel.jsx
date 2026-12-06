import DailyClusteringPanel from './DailyClusteringPanel';
import './ClusteringPanel.css';

function ClusteringPanel() {

  return (

    <section
      className="ai-panel"
      aria-labelledby="ai-title"
    >

      <div className="ai-panel-heading">

        <div>

          <h2 id="ai-title">
            Pengelolaan Analisis AI
          </h2>

          <p>
            Kelola hasil analisis pola keterisian
            tong sampah harian.
          </p>

        </div>

        <span className="ai-mode">
          Khusus Admin
        </span>

      </div>

      <DailyClusteringPanel />

    </section>

  );

}

export default ClusteringPanel;
