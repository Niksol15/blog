#include <print>

struct Point {
    int x;
    int y;
};

[[gnu::noinline]] int increment_then_sum(const Point& point, int& value) {
    ++value;
    return point.x + point.y;
}

int main() {
    Point position{5, 7};
    std::println("{}", increment_then_sum(position, position.y));
}
