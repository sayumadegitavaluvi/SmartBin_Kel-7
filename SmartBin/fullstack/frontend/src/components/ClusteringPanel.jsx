import DailyClusteringPanel from './DailyClusteringPanel';
import './ClusteringPanel.css';

function ClusteringPanel() {
  return (
    <section className="ai-panel" aria-labelledby="ai-title">
      <div className="ai-panel-heading">
        <div>
          <h2 id="ai-title">Analisis AI Clustering Harian</h2>
          <p>
            Analisis pola kepenuhan berdasarkan histori sensor
            menggunakan algoritma K-Means harian.
          </p>
        </div>
        <span className="ai-mode">Mode Pengujian</span>
      </div>

      <DailyClusteringPanel />
    </section>
  );
}

export default ClusteringPanel;
