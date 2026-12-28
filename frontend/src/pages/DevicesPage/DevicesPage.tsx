import { PageHeader } from "@/components/PageHeader/PageHeader";
import { useDevices } from "@/hooks/useDevices";
import { floorNames } from "@/utils/floorSummary";
import styles from "./DevicesPage.module.css";
import { FloorSection } from "./FloorSection";

export function DevicesPage() {
  const { devices, error, updateDevice } = useDevices();

  const floors = floorNames(devices);

  return (
    <>
      <PageHeader title="Devices" />
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      {floors.map((floor) => (
        <FloorSection
          key={floor}
          name={floor}
          devices={devices.filter((d) => d.room === floor)}
          onUpdate={updateDevice}
        />
      ))}
    </>
  );
}
