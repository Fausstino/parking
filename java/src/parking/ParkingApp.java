package parking;

import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.*;
import java.util.*;

/** Educational parking planner. Input and output are UTF-8 TSV, no dependencies. */
public final class ParkingApp {
    private ParkingApp() { }
    public abstract static class Entity {
        private final String id;
        protected Entity(String id) {
            if (id == null || id.isBlank()) throw new IllegalArgumentException("Empty identifier");
            this.id = id;
        }
        public final String id() { return id; }
        public abstract String kind();
    }
    public static final class Zone extends Entity {
        private final int places;
        private final BigDecimal coefficient;
        private final List<String> services;
        Zone(String id, int places, BigDecimal coefficient, List<String> services) {
            super(id);
            if (places <= 0 || coefficient.signum() <= 0) throw new IllegalArgumentException("Invalid zone");
            this.places = places; this.coefficient = coefficient; this.services = List.copyOf(services);
        }
        @Override public String kind() { return "ZONE"; }
        public int places() { return places; }
    }
    public static final class Crew extends Entity {
        private final long capacity;
        Crew(String id, BigDecimal hours) {
            super(id); if (hours.signum() <= 0) throw new IllegalArgumentException("Invalid capacity");
            capacity = hundredths(hours);
        }
        @Override public String kind() { return "CREW"; }
        public long capacity() { return capacity; }
    }
    public record Session(String id, String zone, LocalDateTime entry, LocalDateTime exit) {
        public Session {
            if (exit.isBefore(entry)) throw new IllegalArgumentException("Exit before entry");
        }
    }
    public record Tariff(int startHour, int endHour, BigDecimal rate) {
        public Tariff {
            if (startHour < 0 || endHour > 24 || startHour >= endHour || rate.signum() < 0)
                throw new IllegalArgumentException("Invalid tariff");
        }
    }
    public record Service(String code, String periodicity, BigDecimal norm) {
        public Service {
            if (!Set.of("daily", "weekly", "monthly").contains(periodicity) || norm.signum() <= 0)
                throw new IllegalArgumentException("Invalid service");
        }
    }
    public record Task(LocalDate date, String zone, String service, long hours100) { }
    public record Assignment(Task task, String crew) { }
    public interface CostPolicy {
        long cents(Session session, Zone zone, List<Tariff> tariffs, int freeMinutes);
    }
    public static final class PeriodTariffPolicy implements CostPolicy {
        @Override public long cents(Session s, Zone z, List<Tariff> tariffs, int freeMinutes) {
            if (freeMinutes < 0) throw new IllegalArgumentException("Invalid free interval");
            LocalDateTime paid = s.entry().plusMinutes(freeMinutes);
            BigDecimal amount = BigDecimal.ZERO;
            if (!s.exit().isAfter(paid)) return 0;
            for (LocalDate day = paid.toLocalDate(); !day.isAfter(s.exit().toLocalDate()); day = day.plusDays(1)) {
                LocalDateTime midnight = day.atStartOfDay();
                for (Tariff t : tariffs) {
                    LocalDateTime left = paid.isAfter(midnight.plusHours(t.startHour())) ? paid : midnight.plusHours(t.startHour());
                    LocalDateTime right = s.exit().isBefore(midnight.plusHours(t.endHour())) ? s.exit() : midnight.plusHours(t.endHour());
                    if (right.isAfter(left)) {
                        BigDecimal seconds = BigDecimal.valueOf(Duration.between(left, right).getSeconds());
                        amount = amount.add(seconds.multiply(t.rate()).multiply(z.coefficient)
                            .divide(BigDecimal.valueOf(3600), 16, RoundingMode.HALF_UP));
                    }
                }
            }
            return hundredths(amount);
        }
    }
    public interface AssignmentPolicy { List<Assignment> assign(List<Task> tasks, List<Crew> crews); }
    public static final class LeastLoadedPolicy implements AssignmentPolicy {
        @Override public List<Assignment> assign(List<Task> tasks, List<Crew> crews) {
            Set<String> ids = new HashSet<>();
            for (Crew c : crews) if (!ids.add(c.id())) throw new IllegalArgumentException("Duplicate crew");
            List<Task> ordered = new ArrayList<>(tasks);
            ordered.sort(Comparator.comparing(Task::date).thenComparing(Comparator.comparingLong(Task::hours100).reversed()));
            List<Assignment> result = new ArrayList<>();
            Map<String, Long> load = new HashMap<>(); LocalDate day = null;
            for (Task task : ordered) {
                if (task.hours100() <= 0) throw new IllegalArgumentException("Invalid duration");
                if (!task.date().equals(day)) { day = task.date(); load.clear(); }
                Crew chosen = crews.stream()
                    .filter(c -> load.getOrDefault(c.id(), 0L) + task.hours100() <= c.capacity())
                    .min(Comparator.comparingLong((Crew c) -> load.getOrDefault(c.id(), 0L)).thenComparing(Crew::id))
                    .orElse(null);
                result.add(new Assignment(task, chosen == null ? "-" : chosen.id()));
                if (chosen != null) load.merge(chosen.id(), task.hours100(), Long::sum);
            }
            return List.copyOf(result);
        }
    }
    public static final class Planner {
        private final CostPolicy costs;
        private final AssignmentPolicy assignment;
        public Planner(CostPolicy costs, AssignmentPolicy assignment) {
            this.costs = Objects.requireNonNull(costs); this.assignment = Objects.requireNonNull(assignment);
        }
        public List<Task> build(List<Zone> zones, Map<String, Service> services, YearMonth month, Set<LocalDate> holidays) {
            List<Task> tasks = new ArrayList<>();
            for (Zone z : zones) for (String code : z.services) {
                Service s = Objects.requireNonNull(services.get(code), "Unknown service");
                long duration = hundredths(BigDecimal.valueOf(z.places()).multiply(s.norm()).divide(BigDecimal.valueOf(6000), 16, RoundingMode.HALF_UP));
                for (int d = 1; d <= month.lengthOfMonth(); d++) {
                    LocalDate day = month.atDay(d); if (holidays.contains(day)) continue;
                    DayOfWeek weekday = day.getDayOfWeek();
                    boolean include = switch (s.periodicity()) {
                        case "daily" -> weekday.getValue() <= 5;
                        case "weekly" -> weekday == DayOfWeek.WEDNESDAY;
                        case "monthly" -> weekday == DayOfWeek.SATURDAY;
                        default -> throw new IllegalArgumentException("Unknown periodicity");
                    };
                    if (include) { tasks.add(new Task(day,z.id(),code,duration)); if (s.periodicity().equals("monthly")) break; }
                }
            }
            tasks.sort(Comparator.comparing(Task::date).thenComparing(Comparator.comparingLong(Task::hours100).reversed()));
            return List.copyOf(tasks);
        }
        public List<String> run(Input input) {
            List<String> out = new ArrayList<>();
            for (Zone z : input.zones) {
                long total=0; int count=0;
                for (Session s : input.sessions) if (s.zone().equals(z.id())) {
                    long amount = costs.cents(s,z,input.tariffs,input.free);
                    out.add("SESSION\t"+s.id()+"\t"+amount); total += amount; count++;
                }
                out.add("REVENUE\t"+z.id()+"\t"+total+"\t"+count);
            }
            for (Assignment a : assignment.assign(build(input.zones,input.services,input.month,input.holidays),input.crews)) {
                Task t=a.task();out.add("TASK\t"+t.date()+"\t"+t.zone()+"\t"+t.service()+"\t"+t.hours100()+"\t"+a.crew());
            }
            return List.copyOf(out);
        }
    }
    public static final class Input {
        private int free=15;
        private YearMonth month=YearMonth.of(2026,11);
        private final List<Zone> zones=new ArrayList<>();
        private final List<Crew> crews=new ArrayList<>();
        private final List<Session> sessions=new ArrayList<>();
        private final List<Tariff> tariffs=new ArrayList<>();
        private final Map<String,Service> services=new LinkedHashMap<>();
        private final Set<LocalDate> holidays=new HashSet<>();
        public static Input read(Path file) throws IOException {
            Input in = new Input();
            for (String line : Files.readAllLines(file, StandardCharsets.UTF_8)) {
                if (line.isBlank() || line.startsWith("#")) continue;
                String[] a=line.split("\t",-1);
                switch(a[0]) {
                    case "CONFIG" -> {in.month=YearMonth.of(Integer.parseInt(a[1]),Integer.parseInt(a[2]));in.free=Integer.parseInt(a[3]);}
                    case "ZONE" -> in.zones.add(new Zone(a[1],Integer.parseInt(a[2]),new BigDecimal(a[3]),List.of(a[4].split(","))));
                    case "GROUP" -> in.crews.add(new Crew(a[1],new BigDecimal(a[2])));
                    case "SERVICE" -> in.services.put(a[1],new Service(a[1],a[2],new BigDecimal(a[3])));
                    case "TARIFF" -> in.tariffs.add(new Tariff(Integer.parseInt(a[1]),Integer.parseInt(a[2]),new BigDecimal(a[3])));
                    case "HOLIDAY" -> in.holidays.add(LocalDate.parse(a[1]));
                    case "SESSION" -> in.sessions.add(new Session(a[1],a[2],LocalDateTime.parse(a[3]),LocalDateTime.parse(a[4])));
                    default -> throw new IllegalArgumentException("Unknown record: "+a[0]);
                }
            }
            return in;
        }
    }
    private static long hundredths(BigDecimal value) {return value.movePointRight(2).setScale(0,RoundingMode.HALF_UP).longValueExact();}
    public static void main(String[] args) throws IOException {
        if (args.length != 1) throw new IllegalArgumentException("Usage: parking.ParkingApp input.tsv");
        for (String line : new Planner(new PeriodTariffPolicy(),new LeastLoadedPolicy()).run(Input.read(Path.of(args[0]))))
            System.out.println(line);
    }
}
